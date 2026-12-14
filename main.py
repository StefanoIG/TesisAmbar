from fastapi import FastAPI, Depends, Header, HTTPException, Query, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
from datetime import datetime, timedelta
from typing import Optional
import csv
import hashlib
import io
import json

import auth
from database import SessionLocal, get_db, init_db, get_db_info
from models import AccountUser, AppConfig, IntegrationToken, StudentProfile, AttemptHistory, Achievement, DailyStreak, AgentMessage
from schemas import (
    StudentAttemptRequest, FeedbackResponse, StudentProgressResponse,
    StudentProfileResponse,
    ChatMessageRequest, ChatMessageResponse,
    KahootWebhookRequest, QuizizzWebhookRequest,
    LoginRequest, LoginResponse, MeResponse,
    CrearDocenteRequest, DocenteResponse, ActualizarDocenteRequest,
    CrearIntegrationTokenRequest, IntegrationTokenCreatedResponse,
    IntegrationTokenResponse, ActualizarIntegrationTokenRequest,
    LlmConfigResponse, LlmConfigUpdateRequest,
)
from analytics import StudentAnalytics
from ai_engine import get_ai_engine

# Inicializar FastAPI
app = FastAPI(
    title="Agente Educativo Inteligente",
    description="Agente IA para plataformas gamificadas educativas",
    version="1.0.0"
)

# CORS - Permitir requests desde frontend
import os

cors_origins = [
    origin.strip().rstrip("/")
    for origin in os.getenv(
        "CORS_ORIGINS", "http://localhost:5500,http://127.0.0.1:5500"
    ).split(",")
    if origin.strip()
]
if any("*" in origin or origin == "null" for origin in cors_origins):
    raise ValueError("CORS_ORIGINS must contain explicit trusted origins")

app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PATCH", "PUT"],
    allow_headers=["Content-Type", "X-Role-Token", "Authorization"],
)

# ============ STARTUP ============

@app.on_event("startup")
def startup_event():
    """Inicializar BD al arrancar"""
    init_db()
    db = SessionLocal()
    try:
        auth.seed_admin_if_needed(db)
    finally:
        db.close()
    print(f"[OK] BD inicializada: {get_db_info()}")


# ============ RUTAS PÚBLICAS ============

@app.get("/")
def root(db: Session = Depends(get_db)):
    """Información del servidor"""
    engine = get_ai_engine(db)
    return {
        "nombre": "Agente Educativo Inteligente",
        "version": "1.0.0",
        "bd": get_db_info(),
        "ia": {
            "habilitada": engine.ai_enabled,
            "provider": engine.provider,
            "model": engine.model,
        },
        "endpoints": {
            "POST /estudiante/inicio": "Obtener perfil/inicializar",
            "POST /estudiante/intento": "Procesar intento y generar feedback",
            "POST /chatbot/mensaje": "Conversación con memoria interna",
            "GET /estudiante/historial": "Últimos 5 intentos",
            "GET /estudiante/estadisticas": "Datos de progreso completos"
        }
    }


# ============ RUTAS ESTUDIANTE ============

@app.post("/estudiante/inicio", response_model=StudentProfileResponse)
def inicio_estudiante(student_id: str = Query(...), nombre: str = Query(None), db: Session = Depends(get_db)):
    """
    Obtiene o crea el perfil del estudiante
    """
    # Buscar estudiante existente
    estudiante = db.query(StudentProfile).filter(StudentProfile.student_id == student_id).first()
    
    if not estudiante:
        # Crear nuevo
        estudiante = StudentProfile(
            student_id=student_id,
            nombre=nombre or f"Estudiante {student_id}"
        )
        db.add(estudiante)
        db.commit()
        db.refresh(estudiante)
    
    return estudiante


@app.post("/estudiante/intento", response_model=FeedbackResponse)
def procesar_intento(request: StudentAttemptRequest, db: Session = Depends(get_db)):
    """
    Ruta pública real. `enforce_device_key` queda fijo en True acá adentro, en vez de ser
    un parámetro de esta función: FastAPI inspecciona la firma de cualquier función con
    decorador @app.*, y cualquier parámetro que no sea Depends/Body/path se vuelve un
    query param público (POST /estudiante/intento?enforce_device_key=false lo apagaría).
    """
    return _procesar_intento_con_idempotencia(request, db, enforce_device_key=True)


def _procesar_intento_con_idempotencia(
    request: StudentAttemptRequest, db: Session, *, enforce_device_key: bool
) -> FeedbackResponse:
    """
    Process once per optional external event, including concurrent retries.
    `enforce_device_key=True` es solo para la ruta pública (arriba) y el endpoint legacy
    /chatbot. Los webhooks/carga masiva/test-kahoot llaman esta función directo con
    enforce_device_key=False: ya están autenticados por otro mecanismo (X-Role-Token o
    sesión docente/admin) y representan a la institución, no a un visitante anónimo.
    """
    from sqlalchemy.exc import IntegrityError

    def existing_feedback():
        if request.external_event_id is None:
            return None
        existing = db.query(AttemptHistory).filter(
            AttemptHistory.external_event_id == request.external_event_id
        ).first()
        if existing is None:
            return None
        materia = request.materia or request.tema or None
        if (existing.student_id != request.student_id or existing.puntaje != request.puntaje
                or existing.tiempo_respuesta != request.tiempo_respuesta
                or existing.tema != request.tema or existing.materia != materia
                or json.loads(existing.errores or "[]") != (request.errores or [])):
            raise HTTPException(status_code=409, detail="Event ID already used with different attempt data")
        if not existing.feedback_json:
            raise HTTPException(status_code=409, detail="Event response is unavailable")
        return FeedbackResponse.model_validate_json(existing.feedback_json)

    try:
        response = existing_feedback()
        if response is not None:
            return response

        device_key_resultante = None
        if enforce_device_key:
            estudiante = db.query(StudentProfile).filter(
                StudentProfile.student_id == request.student_id
            ).first()
            if estudiante:
                autorizado, device_key_resultante = auth.verificar_o_reclamar_device_key(
                    estudiante, request.device_key
                )
                if not autorizado:
                    db.commit()  # por si alcanzó a reclamar algo (no debería, ya tenía hash)
                    raise HTTPException(
                        status_code=403,
                        detail="Este ID de estudiante ya está en uso desde otro dispositivo.",
                    )
                db.commit()

        respuesta = _procesar_intento(request, db)

        if enforce_device_key:
            if device_key_resultante is None:
                # No existía antes: _procesar_intento lo acaba de crear, reclamarlo ahora.
                estudiante_nuevo = db.query(StudentProfile).filter(
                    StudentProfile.student_id == request.student_id
                ).first()
                _, device_key_resultante = auth.verificar_o_reclamar_device_key(
                    estudiante_nuevo, request.device_key
                )
                db.commit()
            respuesta.device_key = device_key_resultante

        return respuesta
    except IntegrityError:
        db.rollback()
        response = existing_feedback()
        if response is not None:
            return response
        raise
    except Exception:
        db.rollback()
        raise


def _procesar_intento(request: StudentAttemptRequest, db: Session = Depends(get_db)):
    """
    Procesa un intento del estudiante y retorna feedback inteligente
    """

    # Obtener o crear estudiante
    estudiante = db.query(StudentProfile).filter(
        StudentProfile.student_id == request.student_id
    ).first()

    if not estudiante:
        estudiante = StudentProfile(
            student_id=request.student_id,
            nombre=request.nombre
        )
        db.add(estudiante)
        db.flush()

    materia = request.materia or request.tema or None

    # Guardar intento en historial
    errores_json = json.dumps(request.errores) if request.errores else None
    nuevo_intento = AttemptHistory(
        student_id=request.student_id,
        puntaje=request.puntaje,
        tiempo_respuesta=request.tiempo_respuesta,
        errores=errores_json,
        tema=request.tema,
        materia=materia,
        external_event_id=request.external_event_id,
        fecha=request.fecha or datetime.utcnow()
    )
    db.add(nuevo_intento)
    db.flush()

    # ============ ANÁLISIS INTELIGENTE ============

    # 1. Analizar tendencia
    analisis_tendencia = StudentAnalytics.analizar_tendencia(db, request.student_id, materia)
    tendencia = analisis_tendencia["tendencia"]

    # 2. Detectar patrones de error
    patrones = StudentAnalytics.detectar_patrones_error(db, request.student_id, materia)
    errores_frecuentes = patrones["errores_frecuentes"]

    # 3. Actualizar racha diaria
    hoy = datetime.utcnow().date()
    racha = db.query(DailyStreak).filter(DailyStreak.student_id == request.student_id).first()

    if not racha:
        racha = DailyStreak(student_id=request.student_id, dias_consecutivos=1, mejor_racha=1, ultima_fecha=datetime.utcnow())
        db.add(racha)
    else:
        ultima_fecha = racha.ultima_fecha.date() if racha.ultima_fecha else None
        if ultima_fecha == hoy:
            # Ya intentó hoy, no incrementar
            pass
        elif ultima_fecha == hoy - timedelta(days=1):
            # Continuidad de racha
            racha.dias_consecutivos += 1
        else:
            # Racha rota
            racha.dias_consecutivos = 1
            racha.fecha_reset = datetime.utcnow()

        racha.ultima_fecha = datetime.utcnow()

    racha.mejor_racha = max(racha.mejor_racha or 0, racha.dias_consecutivos)
    estudiante.racha_dias = racha.dias_consecutivos

    # 4. Calcular puntos adaptativos
    puntos_obtenidos = StudentAnalytics.calcular_puntos_adaptativos(
        request.puntaje,
        request.tiempo_respuesta,
        tendencia,
        estudiante
    )

    # 5. Evaluar nivel
    nivel = StudentAnalytics.obtener_recomendacion_nivel(request.puntaje, tendencia)

    niveles = ["principiante", "intermedio", "avanzado"]
    nivel_actual = estudiante.nivel_actual if estudiante.nivel_actual in niveles else "principiante"
    indice_nivel = niveles.index(nivel_actual)
    if nivel == "subir":
        indice_nivel = min(indice_nivel + 1, len(niveles) - 1)
    elif nivel == "bajar":
        indice_nivel = max(indice_nivel - 1, 0)
    estudiante.nivel_actual = niveles[indice_nivel]

    # 6. Verificar insignias desbloqueadas
    insignias_nuevas = StudentAnalytics.evaluar_desbloqueos(
        db, request.student_id, request.puntaje, tendencia, puntos_obtenidos,
        mejora_puntaje=analisis_tendencia["cambio"], materia=materia
    )

    # 7. Crear insignias en BD
    for insignia_tipo in insignias_nuevas:
        descripciones = {
            "puntuacion_perfecta": "¡Puntuación perfecta! Conseguiste 100 puntos",
            "racha_3_dias": "¡3 días consecutivos de práctica!",
            "racha_7_dias": "¡7 días consecutivos de práctica!",
            "mejora_30pts": "¡Mejora de 30 puntos! Vas cada vez mejor",
            "consistencia": "¡Consistencia! 5 intentos sin bajar de puntaje"
        }

        nueva_insignia = Achievement(
            student_id=request.student_id,
            tipo_insignia=insignia_tipo,
            descripcion=descripciones.get(insignia_tipo, "Insignia desbloqueada"),
            puntos_premio=15
        )
        db.add(nueva_insignia)
        puntos_obtenidos += 15  # Bonus por insignia

    # 8. Generar feedback base por reglas
    feedback_base = StudentAnalytics.generar_feedback_basico(
        request.puntaje,
        tendencia,
        errores_frecuentes,
        nivel
    )

    # 8.1 Enriquecer feedback con IA (opcional)
    feedback_datos = get_ai_engine(db).generar_feedback(
        puntaje=request.puntaje,
        tendencia=tendencia,
        nivel=nivel,
        errores_frecuentes=errores_frecuentes,
        tema=request.tema,
        mensaje_base=feedback_base["mensaje"],
        recomendacion_base=feedback_base["recomendacion"],
    )

    # 9. Actualizar estudiante
    estudiante.puntos_totales += puntos_obtenidos
    estudiante.racha_dias = racha.dias_consecutivos if racha else 0
    estudiante.ultima_interaccion = datetime.utcnow()

    # ============ RESPUESTA ============

    respuesta = FeedbackResponse(
        mensaje=feedback_datos["mensaje"],
        recomendacion=feedback_datos["recomendacion"],
        nivel=nivel,
        nivel_actual=estudiante.nivel_actual,
        puntos_obtenidos=puntos_obtenidos,
        insignias_desbloqueadas=insignias_nuevas if insignias_nuevas else None,
        fuente=feedback_datos.get("fuente", "reglas")
    )
    nuevo_intento.feedback_json = respuesta.model_dump_json()
    db.commit()
    return respuesta


@app.get("/sistema/ia")
def estado_ia(db: Session = Depends(get_db)):
    """Muestra el estado de la capa IA y si esta operativa."""
    engine = get_ai_engine(db)
    provider_ready = False
    if engine.provider == "openai":
        provider_ready = bool(engine.openai_api_key)
    elif engine.provider == "openai_compatible":
        provider_ready = bool(engine.ai_api_key)
    elif engine.provider == "anthropic":
        provider_ready = bool(engine.anthropic_api_key)
    elif engine.provider == "gemini":
        provider_ready = bool(engine.gemini_api_key)

    return {
        "ai_enabled": engine.ai_enabled,
        "provider": engine.provider,
        "model": engine.model,
        "provider_ready": provider_ready,
        "modo_actual": "ia" if (engine.ai_enabled and provider_ready) else "reglas"
    }


@app.get("/estudiante/historial", response_model=StudentProgressResponse)
def obtener_historial(
    student_id: str = Query(...),
    db: Session = Depends(get_db)
):
    """
    Obtiene historial y progreso del estudiante
    """
    estudiante = db.query(StudentProfile).filter(
        StudentProfile.student_id == student_id
    ).first()
    
    if not estudiante:
        raise HTTPException(status_code=404, detail="Estudiante no encontrado")
    
    # Calcular promedio
    promedio = StudentAnalytics.calcular_promedio_desempen(db, student_id)
    
    # Últimos intentos
    ultimos = db.query(AttemptHistory).filter(
        AttemptHistory.student_id == student_id
    ).order_by(AttemptHistory.fecha.desc()).limit(5).all()
    
    # Tendencia
    analisis = StudentAnalytics.analizar_tendencia(db, student_id)
    tendencia = analisis["tendencia"]
    
    return StudentProgressResponse(
        student_id=student_id,
        nombre=estudiante.nombre,
        nivel_actual=estudiante.nivel_actual,
        puntos_totales=estudiante.puntos_totales,
        racha_dias=estudiante.racha_dias,
        promedio_puntaje=promedio,
        ultimos_intentos=len(ultimos),
        tendencia=tendencia
    )


@app.get("/estudiante/estadisticas")
def obtener_estadisticas(
    student_id: str = Query(...),
    db: Session = Depends(get_db)
):
    """
    Estadísticas completas del estudiante
    """
    estudiante = db.query(StudentProfile).filter(
        StudentProfile.student_id == student_id
    ).first()
    
    if not estudiante:
        raise HTTPException(status_code=404, detail="Estudiante no encontrado")
    
    # Intentos
    intentos = db.query(AttemptHistory).filter(
        AttemptHistory.student_id == student_id
    ).all()
    
    # Logros
    logros = db.query(Achievement).filter(
        Achievement.student_id == student_id
    ).all()
    
    # Análisis
    analisis_tendencia = StudentAnalytics.analizar_tendencia(db, student_id)
    patrones = StudentAnalytics.detectar_patrones_error(db, student_id)
    
    return {
        "perfil": StudentProfileResponse.model_validate(estudiante),
        "total_intentos": len(intentos),
        "promedio": StudentAnalytics.calcular_promedio_desempen(db, student_id),
        "tendencia": analisis_tendencia["tendencia"],
        "cambio_reciente": analisis_tendencia["cambio"],
        "errores_frecuentes": patrones["errores_frecuentes"],
        "logros_desbloqueados": len(logros),
        "ultimos_intentos": [
            {
                "puntaje": i.puntaje,
                "fecha": i.fecha.isoformat(),
                "tema": i.tema,
                "tiempo": i.tiempo_respuesta
            }
            for i in sorted(intentos, key=lambda x: x.fecha, reverse=True)[:5]
        ]
    }


# ============ PANEL DOCENTE ============
# Vista agregada del curso completo, para que el docente no tenga que
# revisar estudiante por estudiante (responde al problema planteado en
# el Cap. I: seguimiento individual difícil en grupos numerosos).

def _resumen_individual(db: Session, student_id: str) -> Optional[dict]:
    """Arma el resumen de un estudiante reutilizando la lógica de analytics.py"""
    estudiante = db.query(StudentProfile).filter(
        StudentProfile.student_id == student_id
    ).first()

    if not estudiante:
        return None

    tendencia = StudentAnalytics.analizar_tendencia(db, student_id)
    patrones = StudentAnalytics.detectar_patrones_error(db, student_id)
    promedio = StudentAnalytics.calcular_promedio_desempen(db, student_id)

    return {
        "student_id": estudiante.student_id,
        "nombre": estudiante.nombre,
        "nivel_actual": estudiante.nivel_actual,
        "promedio": promedio,
        "tendencia": tendencia["tendencia"],
        "racha_dias": estudiante.racha_dias,
        "puntos_totales": estudiante.puntos_totales,
        "errores_frecuentes": patrones["errores_frecuentes"],
        "ultima_interaccion": estudiante.ultima_interaccion.isoformat() if estudiante.ultima_interaccion else None
    }


def require_integracion(
    x_role_token: Optional[str] = Header(None), db: Session = Depends(get_db)
) -> IntegrationToken:
    """Token de servicio emitido por el admin (BD, no env var) para webhooks server-to-server."""
    if not x_role_token:
        raise HTTPException(status_code=401, detail="Invalid or missing integration token")
    token = auth.validate_integration_token(db, x_role_token)
    if not token:
        raise HTTPException(status_code=401, detail="Invalid, expired, or revoked integration token")
    return token


def _bearer_token(authorization: Optional[str] = Header(None)) -> str:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="Invalid or missing session token")
    return authorization.split(" ", 1)[1].strip()


def require_docente(
    token: str = Depends(_bearer_token), db: Session = Depends(get_db)
) -> AccountUser:
    """Login real por sesión: acepta rol docente o admin."""
    user = auth.validate_session(db, token)
    if not user or user.role not in ("docente", "admin"):
        raise HTTPException(status_code=401, detail="Invalid or expired session")
    return user


def require_admin(
    token: str = Depends(_bearer_token), db: Session = Depends(get_db)
) -> AccountUser:
    """Login real por sesión: exige rol admin (401 sin sesión válida, 403 si no es admin)."""
    user = auth.validate_session(db, token)
    if not user:
        raise HTTPException(status_code=401, detail="Invalid or expired session")
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="Admin role required")
    return user


# ============ AUTENTICACIÓN (docente/admin) ============

@app.post("/auth/login", response_model=LoginResponse)
def login(request: LoginRequest, db: Session = Depends(get_db)):
    """Login de docente/admin con usuario y contraseña."""
    user = auth.login(db, request.username, request.password)
    if not user:
        raise HTTPException(status_code=401, detail="Invalid credentials")
    token = auth.create_session(db, user)
    return LoginResponse(token=token, role=user.role, username=user.username)


@app.post("/auth/logout")
def logout(token: str = Depends(_bearer_token), db: Session = Depends(get_db)):
    """Invalida la sesión actual."""
    auth.invalidate_session(db, token)
    return {"detail": "logged out"}


@app.get("/auth/me", response_model=MeResponse)
def me(user: AccountUser = Depends(require_docente)):
    """Usuario actual a partir de la sesión (útil para el frontend)."""
    return MeResponse(username=user.username, role=user.role)


@app.get("/docente/resumen-curso", dependencies=[Depends(require_docente)])
def resumen_curso(
    student_ids: Optional[str] = Query(
        None,
        description="Lista de student_id separados por coma. Si se omite, se usan todos los estudiantes registrados."
    ),
    db: Session = Depends(get_db)
):
    """
    Vista agregada para el docente: resumen de todos los estudiantes de un curso.
    Ejemplo: GET /docente/resumen-curso?student_ids=A01,A02,A03
    Sin parámetro, devuelve a todos los estudiantes que existen en la base de datos.
    """
    if student_ids:
        ids = [s.strip() for s in student_ids.split(",") if s.strip()]
    else:
        ids = [e.student_id for e in db.query(StudentProfile).all()]

    resumenes = [r for r in (_resumen_individual(db, sid) for sid in ids) if r is not None]

    if resumenes:
        promedio_curso = round(sum(r["promedio"] for r in resumenes) / len(resumenes), 2)
    else:
        promedio_curso = 0.0

    return {
        "total_estudiantes": len(resumenes),
        "promedio_curso": promedio_curso,
        "estudiantes": sorted(resumenes, key=lambda r: r["promedio"])
    }


@app.get("/docente/alertas", dependencies=[Depends(require_docente)])
def alertas_curso(
    student_ids: Optional[str] = Query(
        None,
        description="Lista de student_id separados por coma. Si se omite, se usan todos los estudiantes registrados."
    ),
    umbral_promedio: float = Query(60.0, description="Promedio mínimo antes de generar alerta"),
    db: Session = Depends(get_db)
):
    """
    Devuelve solo los estudiantes que necesitan atención prioritaria:
    tendencia "bajando" o promedio por debajo del umbral.
    Ejemplo: GET /docente/alertas?student_ids=A01,A02,A03
    """
    if student_ids:
        ids = [s.strip() for s in student_ids.split(",") if s.strip()]
    else:
        ids = [e.student_id for e in db.query(StudentProfile).all()]

    resumenes = [r for r in (_resumen_individual(db, sid) for sid in ids) if r is not None]

    alertas = []
    for r in resumenes:
        motivos = []
        if r["tendencia"] == "bajando":
            motivos.append("Tendencia a la baja en los últimos intentos")
        if r["promedio"] < umbral_promedio:
            motivos.append(f"Promedio ({r['promedio']}) por debajo del umbral ({umbral_promedio})")
        if motivos:
            alertas.append({**r, "motivos": motivos})

    return {
        "total_alertas": len(alertas),
        "umbral_promedio": umbral_promedio,
        "estudiantes_en_riesgo": alertas
    }


# ============ ADMINISTRACIÓN DE CUENTAS DOCENTE/ADMIN ============

@app.post("/admin/docentes", response_model=DocenteResponse, dependencies=[Depends(require_admin)])
def crear_docente(request: CrearDocenteRequest, db: Session = Depends(get_db)):
    """Admin crea una cuenta nueva de docente o admin."""
    if db.query(AccountUser).filter(AccountUser.username == request.username).first():
        raise HTTPException(status_code=409, detail="Username already exists")

    password_hash, password_salt = auth.create_password(request.password)
    user = AccountUser(
        username=request.username,
        password_hash=password_hash,
        password_salt=password_salt,
        role=request.role,
        activo=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@app.get("/admin/docentes", response_model=list[DocenteResponse], dependencies=[Depends(require_admin)])
def listar_docentes(db: Session = Depends(get_db)):
    """Admin lista todas las cuentas de docente/admin."""
    return db.query(AccountUser).all()


@app.patch("/admin/docentes/{user_id}", response_model=DocenteResponse)
def actualizar_docente(
    user_id: int,
    request: ActualizarDocenteRequest,
    admin: AccountUser = Depends(require_admin),
    db: Session = Depends(get_db)
):
    """Admin activa/desactiva una cuenta. No puede desactivarse si es el único admin activo."""
    user = db.query(AccountUser).filter(AccountUser.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    if request.activo is False and user.id == admin.id and user.role == "admin":
        admins_activos = db.query(AccountUser).filter(
            AccountUser.role == "admin", AccountUser.activo.is_(True)
        ).count()
        if admins_activos <= 1:
            raise HTTPException(
                status_code=400,
                detail="Cannot deactivate the only active admin account"
            )

    user.activo = request.activo
    db.commit()
    db.refresh(user)
    return user


# ============ TOKENS DE INTEGRACIÓN (ADMIN) ============

@app.post(
    "/admin/integraciones/tokens",
    response_model=IntegrationTokenCreatedResponse,
    dependencies=[Depends(require_admin)],
)
def crear_integration_token(
    request: CrearIntegrationTokenRequest,
    admin: AccountUser = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Admin emite un token de servicio para webhooks de integración. El valor en texto
    plano solo se devuelve en esta respuesta, nunca más se puede recuperar."""
    token = auth.create_integration_token(db, request.label, request.ttl_horas, admin.username)
    registro = db.query(IntegrationToken).filter(
        IntegrationToken.token_hash == auth._hash_token(token)
    ).first()
    return IntegrationTokenCreatedResponse(
        id=registro.id, label=registro.label, token=token, expira_en=registro.expira_en
    )


@app.get(
    "/admin/integraciones/tokens",
    response_model=list[IntegrationTokenResponse],
    dependencies=[Depends(require_admin)],
)
def listar_integration_tokens(db: Session = Depends(get_db)):
    """Admin lista todos los tokens de integración, sin el valor en texto plano."""
    ahora = datetime.utcnow()
    return [
        IntegrationTokenResponse(
            id=t.id, label=t.label, creado_en=t.creado_en, expira_en=t.expira_en,
            revocado=t.revocado, expirado=t.expira_en < ahora,
        )
        for t in db.query(IntegrationToken).all()
    ]


@app.patch(
    "/admin/integraciones/tokens/{token_id}",
    dependencies=[Depends(require_admin)],
)
def actualizar_integration_token(
    token_id: int, request: ActualizarIntegrationTokenRequest, db: Session = Depends(get_db)
):
    """Admin revoca un token de integración."""
    if not auth.revoke_integration_token(db, token_id):
        raise HTTPException(status_code=404, detail="Token not found")
    return {"detail": "token revocado"}


# ============ CONFIG DE IA (ADMIN) ============

def _mask_key(valor: Optional[str]) -> Optional[str]:
    """Nunca devolver una API key completa: solo un indicio de que está configurada."""
    if not valor:
        return None
    if len(valor) <= 12:
        return "***configurada***"
    return f"{valor[:3]}...{valor[-4:]}"


# Clave de AppConfig donde se guarda la api_key segun el proveedor seleccionado.
# "openai_compatible" (y cualquier proveedor no listado) usa la key generica "ai_api_key".
_CLAVE_API_KEY_POR_PROVEEDOR = {
    "openai": "openai_api_key",
    "anthropic": "anthropic_api_key",
    "gemini": "gemini_api_key",
}


@app.get("/admin/config/llm", response_model=LlmConfigResponse, dependencies=[Depends(require_admin)])
def obtener_config_llm(db: Session = Depends(get_db)):
    """Config actual del motor de IA. Las API keys van enmascaradas, nunca completas."""
    engine = get_ai_engine(db)
    return LlmConfigResponse(
        ai_enabled=engine.ai_enabled,
        ai_provider=engine.provider,
        ai_model=engine.model,
        ai_base_url=engine.base_url,
        openai_api_key=_mask_key(engine.openai_api_key),
        anthropic_api_key=_mask_key(engine.anthropic_api_key),
        gemini_api_key=_mask_key(engine.gemini_api_key),
        ai_api_key=_mask_key(engine.ai_api_key),
    )


@app.put("/admin/config/llm", response_model=LlmConfigResponse, dependencies=[Depends(require_admin)])
def actualizar_config_llm(request: LlmConfigUpdateRequest, db: Session = Depends(get_db)):
    """Guarda config de IA en BD, para cambiarla sin redeploy. api_key es opcional."""

    def _set(clave: str, valor: str) -> None:
        fila = db.query(AppConfig).filter(AppConfig.clave == clave).first()
        if fila:
            fila.valor = valor
            fila.actualizado_en = datetime.utcnow()
        else:
            db.add(AppConfig(clave=clave, valor=valor, actualizado_en=datetime.utcnow()))

    if request.ai_enabled is not None:
        _set("ai_enabled", "true" if request.ai_enabled else "false")
    if request.ai_provider is not None:
        _set("ai_provider", request.ai_provider)
    if request.ai_model is not None:
        _set("ai_model", request.ai_model)
    if request.ai_base_url is not None:
        _set("ai_base_url", request.ai_base_url)

    if request.api_key:
        proveedor_actual = (request.ai_provider or get_ai_engine(db).provider).lower()
        clave_api_key = _CLAVE_API_KEY_POR_PROVEEDOR.get(proveedor_actual, "ai_api_key")
        _set(clave_api_key, request.api_key)

    db.commit()
    return obtener_config_llm(db)


# ============ RUTA COMPATIBILIDAD (ANTIGUO ENDPOINT) ============

@app.post("/chatbot")
def chatbot_legacy(request: StudentAttemptRequest, db: Session = Depends(get_db)):
    """
    Endpoint legacy para compatibilidad con frontend antiguo. Sin dependencies=[...]:
    es tan público y anónimo como /estudiante/intento, así que lleva la misma protección.
    """
    return _procesar_intento_con_idempotencia(request, db, enforce_device_key=True)


@app.post("/chatbot/mensaje", response_model=ChatMessageResponse)
def chatbot_mensaje(request: ChatMessageRequest, db: Session = Depends(get_db)):
    """Conversación con memoria interna por estudiante."""
    estudiante = db.query(StudentProfile).filter(
        StudentProfile.student_id == request.student_id
    ).first()

    if not estudiante:
        estudiante = StudentProfile(
            student_id=request.student_id,
            nombre=request.nombre or f"Estudiante {request.student_id}"
        )
        db.add(estudiante)
        db.commit()
        db.refresh(estudiante)

    autorizado, device_key_resultante = auth.verificar_o_reclamar_device_key(
        estudiante, request.device_key
    )
    if not autorizado:
        db.commit()  # por si alcanzó a reclamar algo (no debería, ya tenía hash)
        raise HTTPException(
            status_code=403,
            detail="Este ID de estudiante ya está en uso desde otro dispositivo.",
        )
    db.commit()

    db.add(AgentMessage(
        student_id=request.student_id,
        rol="user",
        mensaje=request.mensaje,
        fecha=datetime.utcnow()
    ))
    db.commit()

    historial_db = db.query(AgentMessage).filter(
        AgentMessage.student_id == request.student_id
    ).order_by(AgentMessage.fecha.desc()).limit(8).all()

    historial = [
        {"rol": item.rol, "mensaje": item.mensaje}
        for item in reversed(historial_db)
    ]

    intentos_recientes = db.query(AttemptHistory).filter(
        AttemptHistory.student_id == request.student_id
    ).order_by(AttemptHistory.fecha.desc()).limit(3).all()

    contexto_parts = []
    if estudiante.nombre:
        contexto_parts.append(f"Nombre: {estudiante.nombre}")
    contexto_parts.append(f"Nivel: {estudiante.nivel_actual}")
    contexto_parts.append(f"Puntos totales: {estudiante.puntos_totales}")
    contexto_parts.append(f"Racha: {estudiante.racha_dias}")
    if intentos_recientes:
        contexto_parts.append(
            "Ultimos puntajes: " + ", ".join(str(int(x.puntaje)) for x in intentos_recientes)
        )

    contexto_estudiante = " | ".join(contexto_parts)

    respuesta = get_ai_engine(db).generar_respuesta_chat(
        mensaje_usuario=request.mensaje,
        historial=historial,
        contexto_estudiante=contexto_estudiante,
    )

    db.add(AgentMessage(
        student_id=request.student_id,
        rol="assistant",
        mensaje=respuesta["respuesta"],
        fecha=datetime.utcnow()
    ))
    db.commit()

    return ChatMessageResponse(
        student_id=request.student_id,
        respuesta=respuesta["respuesta"],
        fuente=respuesta["fuente"],
        historial_usado=len(historial),
        contexto=contexto_estudiante,
        device_key=device_key_resultante,
    )


# ============ INTEGRACIONES CON PLATAFORMAS GAMIFICADAS ============
# Para demostración de integración con Kahoot, Quizizz, Classcraft, etc.
# NOTA: esto es una SIMULACIÓN. Los datos se ingresan manualmente desde el
# formulario para imitar lo que la plataforma real enviaría; no hay conexión
# real a los servidores de Kahoot/Quizizz (no ofrecen webhooks públicos).

def _procesar_intento_webhook(
    db: Session, student_id: str, nombre: Optional[str], score: float,
    time_spent: Optional[float], errors: Optional[list], materia: Optional[str], tema: Optional[str]
) -> FeedbackResponse:
    """Arma el intento a partir de un payload de webhook (Kahoot/Quizizz) y lo procesa."""
    tema_completo = tema or materia or "General"
    if materia and tema:
        tema_completo = f"{materia} - {tema}"

    intento = StudentAttemptRequest(
        student_id=student_id,
        nombre=nombre,
        puntaje=score,
        tiempo_respuesta=time_spent,
        errores=errors,
        tema=tema_completo,
    )
    return _procesar_intento_con_idempotencia(intento, db, enforce_device_key=False)


@app.post("/integraciones/kahoot/webhook", dependencies=[Depends(require_integracion)])
def procesar_kahoot_webhook(request: KahootWebhookRequest, db: Session = Depends(get_db)):
    """Webhook JSON para Kahoot adaptado al contexto educativo."""
    feedback = _procesar_intento_webhook(
        db, request.student_id, request.nombre, request.score, request.time_spent,
        request.errors, request.materia, request.tema
    )

    return {
        **feedback.model_dump(),
        "plataforma": "kahoot",
        "tipo_integracion": "webhook_json",
        "materia": request.materia,
        "tema": request.tema,
        "resultado_plataforma": {
            "correct_answers": request.correct_answers,
            "incorrect_answers": request.incorrect_answers,
            "time_spent": request.time_spent,
            "errors": request.errors,
        },
        "accion_kahoot": {
            "mostrar_insignia": feedback.insignias_desbloqueadas is not None,
            "siguiente_nivel": feedback.nivel,
            "desbloquear_contenido": f"{request.materia or 'Materia'} Avanzado" if request.score >= 80 else None,
        },
    }


@app.post("/integraciones/quizizz/webhook", dependencies=[Depends(require_integracion)])
def procesar_quizizz_webhook(request: QuizizzWebhookRequest, db: Session = Depends(get_db)):
    """Webhook JSON para Quizizz adaptado al entorno educativo."""
    feedback = _procesar_intento_webhook(
        db, request.student_id, request.nombre, request.score, request.time_spent,
        request.errors, request.materia, request.tema
    )

    return {
        **feedback.model_dump(),
        "plataforma": "quizizz",
        "tipo_integracion": "webhook_json",
        "materia": request.materia,
        "tema": request.tema,
        "quiz_id": request.quiz_id,
        "resultado_plataforma": {
            "answers": request.answers,
            "time_spent": request.time_spent,
            "errors": request.errors,
        },
        "quizizz_actions": {
            "award_points": feedback.puntos_obtenidos,
            "unlock_next_quiz": feedback.nivel == "subir",
            "recommend_remediation": feedback.recomendacion,
        },
    }


@app.post("/integraciones/classcraft/resultado", dependencies=[Depends(require_integracion)])
def procesar_classcraft(
    student_id: str = Query(...),
    score: int = Query(...),
    topic: str = Query(...),
    db: Session = Depends(get_db)
):
    """
    Integración con Classcraft (LMS gamificado).
    """
    request = StudentAttemptRequest(
        student_id=student_id,
        puntaje=float(score),
        tema=topic
    )

    feedback = _procesar_intento_con_idempotencia(request, db, enforce_device_key=False)
    
    return {
        **feedback.model_dump(),
        "plataforma": "classcraft",
        "classcraft_api": {
            "experience_points": feedback.puntos_obtenidos,
            "achievement_unlocked": feedback.insignias_desbloqueadas[0] if feedback.insignias_desbloqueadas else None,
            "custom_feedback": feedback.mensaje
        }
    }


def _valor_fila(fila: dict, columna: str):
    """Busca el valor de una columna por nombre, case-insensitive."""
    for key, value in fila.items():
        if key and str(key).strip().lower() == columna:
            return value
    return None


def _leer_filas_archivo(filename: str, contenido: bytes) -> list:
    """Parsea un .xlsx o .csv y devuelve una lista de dicts (una por fila, header -> valor)."""
    extension = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""

    if extension == "xlsx":
        import openpyxl

        hoja = openpyxl.load_workbook(io.BytesIO(contenido), data_only=True).active
        filas_iter = hoja.iter_rows(values_only=True)
        headers = [str(h).strip() if h is not None else "" for h in (next(filas_iter, None) or [])]
        filas = []
        for fila in filas_iter:
            if fila is None or all(v is None for v in fila):
                continue
            filas.append({headers[i]: fila[i] for i in range(len(headers)) if i < len(fila)})
        return filas

    if extension == "csv":
        texto = contenido.decode("utf-8-sig")
        return [dict(fila) for fila in csv.DictReader(io.StringIO(texto))]

    raise ValueError(f"Extensión de archivo no soportada: .{extension or '(sin extensión)'}")


def _external_event_id_determinista(filename: str, numero_fila: int, student_id: str) -> str:
    """
    external_event_id estable derivado de (nombre de archivo, número de fila, student_id):
    subir el mismo archivo dos veces genera los mismos IDs, y el dedupe ya existente en
    procesar_intento (constraint único + chequeo de evento repetido) evita duplicar intentos.
    """
    base = f"carga-manual:{filename}:{numero_fila}:{student_id}"
    return hashlib.sha256(base.encode("utf-8")).hexdigest()


@app.post("/integraciones/carga-manual/upload", dependencies=[Depends(require_docente)])
def carga_manual_upload(archivo: UploadFile = File(...), db: Session = Depends(get_db)):
    """
    Carga masiva de resultados de un quiz exportado manualmente (ej. Kahoot) a Excel/CSV.
    Procesa fila por fila y es tolerante a fallos parciales: una fila inválida se reporta
    como error pero no aborta el resto del archivo.
    Columnas esperadas (case-insensitive): student_id, nombre (opcional), materia, tema,
    puntaje, tiempo_respuesta (opcional), errores (opcional, separados por coma),
    fecha (opcional, formato YYYY-MM-DD; si se omite, usa la fecha/hora actual).
    """
    contenido = archivo.file.read()
    try:
        filas = _leer_filas_archivo(archivo.filename or "", contenido)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    errores_reporte = []
    exitosas = 0

    for indice, fila in enumerate(filas, start=1):
        try:
            student_id = _valor_fila(fila, "student_id")
            materia = _valor_fila(fila, "materia")
            tema = _valor_fila(fila, "tema")
            puntaje = _valor_fila(fila, "puntaje")

            if not student_id or not str(student_id).strip():
                raise ValueError("student_id es obligatorio")
            if not materia or not str(materia).strip():
                raise ValueError("materia es obligatoria")
            if not tema or not str(tema).strip():
                raise ValueError("tema es obligatorio")
            if puntaje is None or str(puntaje).strip() == "":
                raise ValueError("puntaje es obligatorio")

            student_id = str(student_id).strip()

            nombre = _valor_fila(fila, "nombre")
            tiempo_respuesta = _valor_fila(fila, "tiempo_respuesta")
            errores_crudo = _valor_fila(fila, "errores")
            errores_lista = None
            if errores_crudo and str(errores_crudo).strip():
                errores_lista = [e.strip() for e in str(errores_crudo).split(",") if e.strip()]

            external_event_id = _valor_fila(fila, "external_event_id")
            if not external_event_id or not str(external_event_id).strip():
                external_event_id = _external_event_id_determinista(
                    archivo.filename or "archivo", indice, student_id
                )

            fecha_cruda = _valor_fila(fila, "fecha")
            fecha = None
            if isinstance(fecha_cruda, datetime):
                fecha = fecha_cruda
            elif fecha_cruda and str(fecha_cruda).strip():
                try:
                    fecha = datetime.strptime(str(fecha_cruda).strip()[:10], "%Y-%m-%d")
                except ValueError:
                    raise ValueError("fecha debe tener formato YYYY-MM-DD")

            intento = StudentAttemptRequest(
                student_id=student_id,
                nombre=str(nombre).strip() if nombre else None,
                puntaje=float(puntaje),
                tiempo_respuesta=float(tiempo_respuesta) if tiempo_respuesta not in (None, "") else None,
                errores=errores_lista,
                tema=str(tema).strip(),
                materia=str(materia).strip(),
                external_event_id=str(external_event_id).strip(),
                fecha=fecha,
            )
            # Reusa _procesar_intento_con_idempotencia (y no _procesar_intento directo) para
            # heredar el mismo dedupe por external_event_id que ya usa /estudiante/intento.
            # enforce_device_key=False: ya está detrás de require_docente (sesión real).
            _procesar_intento_con_idempotencia(intento, db, enforce_device_key=False)
            exitosas += 1
        except HTTPException as exc:
            errores_reporte.append({"fila": indice, "motivo": str(exc.detail)})
        except Exception as exc:
            errores_reporte.append({"fila": indice, "motivo": str(exc)})

    return {
        "total_filas": len(filas),
        "exitosas": exitosas,
        "fallidas": len(errores_reporte),
        "errores": errores_reporte,
    }


@app.get("/integraciones/documentacion")
def documentacion_integraciones():
    """
    Documentación de cómo integrar tu agente con plataformas gamificadas.
    """
    return {
        "titulo": "Integración con Plataformas Gamificadas",
        "descripcion": "Simulación de webhooks para conectar tu agente a Kahoot, Quizizz y Classcraft. Los datos se ingresan manualmente para imitar lo que la plataforma real enviaría.",
        "plataformas": {
            "kahoot": {
                "endpoint": "POST /integraciones/kahoot/webhook",
                "cuerpo_json": "student_id, nombre, score, materia, tema, correct_answers, incorrect_answers, time_spent, errors",
                "descripcion": "Simula el webhook de un reporte de Kahoot"
            },
            "quizizz": {
                "endpoint": "POST /integraciones/quizizz/webhook",
                "cuerpo_json": "student_id, nombre, score, materia, tema, quiz_id, answers, time_spent, errors",
                "descripcion": "Simula el webhook de un reporte de Quizizz"
            },
            "classcraft": {
                "endpoint": "POST /integraciones/classcraft/resultado",
                "parametros": "student_id, score, topic",
                "descripcion": "Para Classcraft LMS"
            }
        },
        "respuesta_ejemplo": {
            "mensaje": "Feedback personalizado",
            "recomendacion": "Recomendación adaptativa",
            "nivel": "mantener/subir/bajar",
            "puntos_obtenidos": 85,
            "insignias_desbloqueadas": ["racha_3_dias"],
            "plataforma": "kahoot",
            "tipo_integracion": "webhook_json"
        },
        "flujo_completo": "Ver INTEGRACION_PLATAFORMAS.py para documentación completa"
    }


@app.post("/integraciones/test-kahoot", dependencies=[Depends(require_docente)])
def test_kahoot_simulado(db: Session = Depends(get_db)):
    """
    Test rápido simulando una integración con Kahoot (usa la misma lógica
    que el webhook, en lote, para 3 estudiantes de ejemplo).
    Prueba: POST /integraciones/test-kahoot
    """
    # Simular 3 estudiantes haciendo un quiz en Kahoot
    test_data = [
        {"student_id": "A04", "score": 65, "topic": "Ecuaciones lineales"},
        {"student_id": "A05", "score": 82, "topic": "Ecuaciones lineales"},
        {"student_id": "A06", "score": 55, "topic": "Ecuaciones lineales"}
    ]
    
    resultados = []
    for datos in test_data:
        request = StudentAttemptRequest(
            student_id=datos["student_id"],
            puntaje=float(datos["score"]),
            tema=datos["topic"]
        )
        feedback = _procesar_intento_con_idempotencia(request, db, enforce_device_key=False)
        resultados.append({
            "estudiante": datos["student_id"],
            "feedback": feedback.model_dump(),
            "plataforma": "kahoot"
        })
    
    return {
        "test": "Simulación de integración Kahoot",
        "estudiantes_procesados": len(resultados),
        "resultados": resultados,
        "nota": "En producción, Kahoot enviaría estos datos via webhook"
    }

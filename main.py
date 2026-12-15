from fastapi import (
    FastAPI, Depends, Header, HTTPException, Query, Request, UploadFile, File,
    WebSocket, WebSocketDisconnect,
)
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from sqlalchemy import func
from sqlalchemy.orm import Session
from collections import deque
from datetime import datetime, timedelta
from typing import Optional
import asyncio
import csv
import hashlib
import io
import json
import logging
import secrets
import threading
import time
from pathlib import Path

import auth
import cuestionarios
import cursos as cursos_svc
import estudiantes_carga
import integraciones
import periodos as periodos_svc
from database import SessionLocal, get_db, init_db, get_db_info
from models import (
    AccountUser, AppConfig, StudentProfile, AttemptHistory,
    Achievement, DailyStreak, AgentMessage, BannedNickname, GameSession,
    Cuestionario, ParticipacionJuego, RespuestaJuego, Curso, Matricula, IntegrationToken,
    PeriodoAcademico,
)
from schemas import (
    StudentAttemptRequest, FeedbackResponse, StudentProgressResponse,
    StudentProfileResponse,
    ChatMessageRequest, ChatMessageResponse, IntentoEstudianteRequest,
    AsistenteMensajeRequest, AsistenteMensajeResponse,
    LoginRequest, LoginResponse, MeResponse, RegistroEstudianteRequest,
    CrearDocenteRequest, DocenteResponse, ActualizarDocenteRequest,
    CuestionarioIn, CursoIn, UnirseCursoRequest, CambiarPasswordRequest,
    VerificarPasswordRequest,
    CrearPeriodoRequest, ActualizarPeriodoRequest,
    CrearIntegrationTokenRequest, IntegrationTokenCreatedResponse, IntegrationTokenResponse,
    ActualizarIntegrationTokenRequest, IntegracionToggleRequest,
    KahootWebhookRequest, QuizizzWebhookRequest, ClasscraftWebhookRequest,
    LlmConfigResponse, LlmConfigUpdateRequest,
    CrearJuegoRequest, CrearJuegoResponse, JuegoEstadoResponse,
    BannedNicknameRequest, BannedNicknameResponse,
)
from analytics import StudentAnalytics
from ai_engine import DEFAULT_SYSTEM_PROMPT, get_ai_engine, normalizar_seccion

logger = logging.getLogger("main")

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
        "CORS_ORIGINS",
        "http://localhost:5500,http://127.0.0.1:5500,http://localhost:5173,http://127.0.0.1:5173",
    ).split(",")
    if origin.strip()
]
if any("*" in origin or origin == "null" for origin in cors_origins):
    raise ValueError("CORS_ORIGINS must contain explicit trusted origins")

app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE"],
    allow_headers=["Content-Type", "Authorization"],
    # Lets the frontend read the export filename when served from another origin (Vite dev).
    expose_headers=["Content-Disposition"],
)

# ============ STARTUP ============

@app.on_event("startup")
def startup_event():
    """Inicializar BD al arrancar"""
    init_db()
    db = SessionLocal()
    try:
        auth.seed_admin_if_needed(db)
        periodos_svc.seed_periodo_inicial(db)
        cuestionarios.seed_cuestionario_ejemplo(db)
    finally:
        db.close()
    print(f"[OK] BD inicializada: {get_db_info()}")



# ============ RATE LIMITING EN MEMORIA ============


class InMemoryRateLimiter:
    """Rate limiter ligero por ventana deslizante en memoria (un solo proceso)."""

    def __init__(self) -> None:
        self._buckets: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def allow(self, key: str, limit: int, window_seconds: int) -> tuple[bool, float]:
        ahora = time.monotonic()
        corte = ahora - window_seconds
        with self._lock:
            if len(self._buckets) > 10_000:
                expiradas = [k for k, q in self._buckets.items() if not q or q[-1] <= corte]
                for k in expiradas:
                    del self._buckets[k]
            cola = self._buckets.get(key)
            if cola is None:
                cola = deque()
                self._buckets[key] = cola
            while cola and cola[0] <= corte:
                cola.popleft()
            if len(cola) >= limit:
                retry_after = max(1.0, window_seconds - (ahora - cola[0]))
                return False, retry_after
            cola.append(ahora)
            return True, 0.0

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()


_rate_limiter = InMemoryRateLimiter()


def reset_rate_limiter() -> None:
    """Limpia los contadores de rate limiting (útil para tests)."""
    _rate_limiter.reset()


def _rate_limit_enabled() -> bool:
    env_val = os.getenv("RATE_LIMIT_ENABLED")
    if env_val is not None:
        return env_val.strip().lower() not in ("0", "false", "no", "off")
    if os.getenv("TESTING", "").strip().lower() in ("1", "true", "yes"):
        return False
    if os.getenv("PYTEST_CURRENT_TEST"):
        return False
    return True


def _client_ip(req: Request) -> str:
    return req.client.host if req.client and req.client.host else "unknown"


def _rate_limit(bucket: str, limit: int, window_seconds: int = 60):
    def dependencia(req: Request) -> None:
        if not _rate_limit_enabled():
            return
        permitido, retry_after = _rate_limiter.allow(
            f"{bucket}:{_client_ip(req)}", limit, window_seconds
        )
        if not permitido:
            raise HTTPException(
                status_code=429,
                detail="Demasiadas solicitudes. Intenta de nuevo en unos segundos.",
                headers={"Retry-After": str(max(1, int(retry_after)))},
            )
    return dependencia


# ============ RUTAS PÚBLICAS ============

@app.get("/api/info")
def root():
    """Información pública básica del servidor (sin credenciales ni detalles de conexión)."""
    return {
        "nombre": "Agente Educativo Inteligente",
        "version": "1.0.0",
        "estado": "ok",
        "bd": {
            "tipo": get_db_info()["tipo"],
        },
    }



# ============ SESIONES, ROLES Y AUTENTICACIÓN ============

def _bearer_token(authorization: Optional[str] = Header(None)) -> str:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="Invalid or missing session token")
    return authorization.split(" ", 1)[1].strip()


def require_sesion(
    token: str = Depends(_bearer_token), db: Session = Depends(get_db)
) -> AccountUser:
    """Cualquier sesión válida (estudiante, docente o admin). 401 si no hay sesión válida."""
    user = auth.validate_session(db, token)
    if not user:
        raise HTTPException(status_code=401, detail="Invalid or expired session")
    return user


def require_docente(user: AccountUser = Depends(require_sesion)) -> AccountUser:
    """Rol docente o admin (403 si la sesión es de un estudiante)."""
    if user.role not in ("docente", "admin"):
        raise HTTPException(status_code=403, detail="Se requiere rol docente o admin")
    return user


def require_admin(user: AccountUser = Depends(require_sesion)) -> AccountUser:
    """Exige rol admin (401 sin sesión válida, 403 si no es admin)."""
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="Admin role required")
    return user


MENSAJE_CAMBIAR_PASSWORD = "Debes cambiar tu contraseña temporal"


def require_estudiante(user: AccountUser = Depends(require_sesion)) -> AccountUser:
    """Exige rol estudiante (403 si la sesión es de docente/admin). Mientras la cuenta tenga una
    contraseña temporal (`debe_cambiar_password`) solo se permite /auth/cambiar-password, /auth/me y /auth/logout."""
    if user.role != "estudiante":
        raise HTTPException(status_code=403, detail="Se requiere una cuenta de estudiante")
    if user.debe_cambiar_password:
        raise HTTPException(status_code=403, detail=MENSAJE_CAMBIAR_PASSWORD)
    return user


def _perfil_estudiante(db: Session, user: AccountUser) -> StudentProfile:
    """StudentProfile enlazado a la cuenta de estudiante (se crea si faltara)."""
    student_id = auth.student_id_de_usuario(user.username)
    perfil = db.query(StudentProfile).filter(StudentProfile.student_id == student_id).first()
    if not perfil:
        perfil = StudentProfile(student_id=student_id, nombre=user.username)
        db.add(perfil)
        db.commit()
        db.refresh(perfil)
    return perfil


def _respuesta_sesion(db: Session, token: str, user: AccountUser) -> LoginResponse:
    nombre = student_id = None
    if user.role == "estudiante":
        perfil = _perfil_estudiante(db, user)
        nombre, student_id = perfil.nombre, perfil.student_id
    return LoginResponse(
        token=token, role=user.role, username=user.username, nombre=nombre, student_id=student_id,
        debe_cambiar_password=bool(user.debe_cambiar_password),
    )


@app.post(
    "/auth/login",
    response_model=LoginResponse,
    dependencies=[Depends(_rate_limit("auth_login", 15, 60))],
)
def login(request: LoginRequest, db: Session = Depends(get_db)):
    """Login de estudiante, docente o admin con usuario y contraseña."""
    user = auth.login(db, request.username, request.password)
    if not user:
        raise HTTPException(status_code=401, detail="Invalid credentials")
    token = auth.create_session(db, user)
    return _respuesta_sesion(db, token, user)


@app.post(
    "/auth/registro",
    response_model=LoginResponse,
    dependencies=[Depends(_rate_limit("auth_registro", 10, 60))],
)
def registro_estudiante(request: RegistroEstudianteRequest, db: Session = Depends(get_db)):
    """Registro público de un estudiante: crea cuenta + perfil y devuelve la misma
    respuesta que /auth/login (inicio de sesión automático)."""
    usuario = request.usuario.strip().lower()
    error = auth.validar_registro(request.nombre, usuario, request.password)
    if error:
        raise HTTPException(status_code=422, detail=error)
    curso = None
    if (request.codigo_curso or "").strip():
        # Se valida ANTES de crear la cuenta: un código inválido no deja una cuenta a medias.
        curso = cursos_svc.buscar_por_codigo(db, request.codigo_curso)
        if curso is None or not curso.activo:
            raise HTTPException(status_code=422, detail="El código de curso no es válido")
    user = auth.registrar_estudiante(db, request.nombre, usuario, request.password)
    if user is None:
        raise HTTPException(status_code=409, detail="Ese nombre de usuario ya está en uso")
    if curso is not None:
        cursos_svc.matricular(db, curso.id, auth.student_id_de_usuario(user.username))
    token = auth.create_session(db, user)
    return _respuesta_sesion(db, token, user)


@app.post("/auth/logout")
def logout(token: str = Depends(_bearer_token), db: Session = Depends(get_db)):
    """Invalida la sesión actual."""
    auth.invalidate_session(db, token)
    return {"detail": "logged out"}


@app.get("/auth/me", response_model=MeResponse)
def me(user: AccountUser = Depends(require_sesion), db: Session = Depends(get_db)):
    """Usuario actual a partir de la sesión (cualquier rol)."""
    nombre = student_id = None
    if user.role == "estudiante":
        perfil = _perfil_estudiante(db, user)
        nombre, student_id = perfil.nombre, perfil.student_id
    return MeResponse(
        username=user.username, role=user.role, nombre=nombre, student_id=student_id,
        debe_cambiar_password=bool(user.debe_cambiar_password),
    )


@app.post("/auth/cambiar-password")
def cambiar_password(
    request: CambiarPasswordRequest,
    token: str = Depends(_bearer_token),
    user: AccountUser = Depends(require_sesion),
    db: Session = Depends(get_db),
):
    """Cambia la contraseña de la sesión (cualquier rol), apaga `debe_cambiar_password` y revoca otras sesiones."""
    error = auth.cambiar_password(
        db, user, request.password_actual, request.password_nueva, current_token=token
    )
    if error:
        raise HTTPException(status_code=400 if "actual no es correcta" in error else 422, detail=error)
    return {"detail": "Contraseña actualizada"}


@app.post(
    "/auth/verificar-password",
    dependencies=[Depends(_rate_limit("auth_verificar_password", 15, 60))],
)
def verificar_password(
    body: VerificarPasswordRequest,
    user: AccountUser = Depends(require_sesion),
):
    """Verifica la contraseña actual del usuario autenticado sin crear una nueva sesión."""
    if not auth.verify_password(body.password, user.password_hash, user.password_salt):
        raise HTTPException(status_code=400, detail="La contraseña no es correcta.")
    return {"ok": True}



# ============ RUTAS ESTUDIANTE (sesión de estudiante) ============

@app.post("/estudiante/inicio", response_model=StudentProfileResponse)
def inicio_estudiante(user: AccountUser = Depends(require_estudiante), db: Session = Depends(get_db)):
    """Perfil del estudiante de la sesión (el student_id sale de la sesión, no del cliente)."""
    return _perfil_estudiante(db, user)


@app.post("/estudiante/intento", response_model=FeedbackResponse)
@app.post("/chatbot", response_model=FeedbackResponse, include_in_schema=False)  # ruta legacy
def procesar_intento(
    request: IntentoEstudianteRequest,
    user: AccountUser = Depends(require_estudiante),
    db: Session = Depends(get_db),
):
    """Procesa un intento del estudiante de la sesión y devuelve feedback."""
    perfil = _perfil_estudiante(db, user)
    intento = StudentAttemptRequest(
        student_id=perfil.student_id, nombre=perfil.nombre, **request.model_dump()
    )
    return _procesar_intento_con_idempotencia(intento, db)


def _procesar_intento_con_idempotencia(
    request: StudentAttemptRequest, db: Session, origen: Optional[str] = None
) -> FeedbackResponse:
    """
    Process once per optional external event, including concurrent retries.
    Es el pipeline único (puntos, racha, insignias, analítica) que comparten el intento
    del estudiante, la carga masiva de Excel y el cierre del juego en vivo.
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
        return _procesar_intento(request, db, origen)
    except IntegrityError:
        db.rollback()
        response = existing_feedback()
        if response is not None:
            return response
        raise
    except Exception:
        db.rollback()
        raise



def _procesar_intento(request: StudentAttemptRequest, db: Session, origen: Optional[str] = None):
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
        origen=origen,
        fecha=request.fecha or datetime.utcnow()
    )
    db.add(nuevo_intento)
    db.flush()

    # ============ ANÁLISIS INTELIGENTE ============

    # 1. Analizar tendencia
    analisis_tendencia = StudentAnalytics.analizar_tendencia(db, request.student_id, materia)
    tendencia = analisis_tendencia["tendencia"]

    # 2. Detectar patrones de error, perfil de velocidad e historial previo para feedback rico
    patrones = StudentAnalytics.detectar_patrones_error(db, request.student_id, materia)
    errores_frecuentes = patrones["errores_frecuentes"]
    errores_detallados = StudentAnalytics.analizar_errores_detallado(db, request.student_id, materia)
    perfil_velocidad = StudentAnalytics.analizar_perfil_velocidad(db, request.student_id, materia)

    previos_query = db.query(AttemptHistory.puntaje).filter(
        AttemptHistory.student_id == request.student_id,
        AttemptHistory.id != nuevo_intento.id,
    )
    if materia is not None:
        previos_query = previos_query.filter(AttemptHistory.materia == materia)
    puntajes_previos = [float(p[0]) for p in previos_query.all()]
    promedio_historico = (
        round(sum(puntajes_previos) / len(puntajes_previos), 2)
        if puntajes_previos else None
    )
    nuevo_record = bool(puntajes_previos) and request.puntaje > max(puntajes_previos)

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
        nivel,
        materia=materia,
        tema=request.tema,
        tiempo_respuesta=request.tiempo_respuesta,
        promedio_historico=promedio_historico,
        errores_superados=errores_detallados["superados"],
        perfil_velocidad=perfil_velocidad,
        nuevo_record=nuevo_record,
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
        materia=materia,
        tiempo_respuesta=request.tiempo_respuesta,
        promedio_historico=promedio_historico,
        diagnostico={
            "errores_detallados": errores_detallados,
            "perfil_velocidad": perfil_velocidad,
            "tendencia_detalle": {
                "pendiente": analisis_tendencia.get("pendiente", 0.0),
                "desviacion": analisis_tendencia.get("desviacion", 0.0),
                "consistencia": analisis_tendencia.get("consistencia", "sin_datos"),
            },
        },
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
    status = get_ai_engine(db).get_status()
    return {
        "ai_enabled": status["ai_enabled"],
        "provider": status["provider"],
        "model": status["model"],
        "provider_ready": status["provider_ready"],
        "modo_actual": status["modo_actual"],
        "ai_system_prompt_custom_activo": status["ai_system_prompt_custom_activo"],
    }



def _ids_estudiantes_de_docente(db: Session, docente_id: int) -> set[str]:
    """student_id de todos los estudiantes matriculados en al menos un curso del docente."""
    filas = (
        db.query(Matricula.student_id)
        .join(Curso, Matricula.curso_id == Curso.id)
        .filter(Curso.docente_id == docente_id)
        .distinct()
        .all()
    )
    return {sid for (sid,) in filas}


def _estudiante_objetivo(student_id: Optional[str], user: AccountUser, db: Session) -> StudentProfile:
    """Un estudiante solo ve lo suyo (ignora `student_id`); docente accede a estudiantes matriculados
    en sus cursos y admin puede consultar a cualquiera con ?student_id=."""
    if user.role == "estudiante":
        if user.debe_cambiar_password:
            raise HTTPException(status_code=403, detail=MENSAJE_CAMBIAR_PASSWORD)
        return _perfil_estudiante(db, user)
    if not student_id:
        raise HTTPException(status_code=422, detail="Indica el student_id del estudiante a consultar")
    estudiante = db.query(StudentProfile).filter(StudentProfile.student_id == student_id).first()
    if not estudiante:
        raise HTTPException(status_code=404, detail="Estudiante no encontrado")
    if user.role != "admin" and estudiante.student_id not in _ids_estudiantes_de_docente(db, user.id):
        raise HTTPException(status_code=403, detail="No tienes permiso para consultar a este estudiante")
    return estudiante


@app.get("/estudiante/historial", response_model=StudentProgressResponse)
def obtener_historial(
    student_id: Optional[str] = Query(None),
    user: AccountUser = Depends(require_sesion),
    db: Session = Depends(get_db)
):
    """
    Historial y progreso del estudiante de la sesión. Docente/admin: ?student_id= de cualquiera.
    """
    estudiante = _estudiante_objetivo(student_id, user, db)
    student_id = estudiante.student_id

    promedio = StudentAnalytics.calcular_promedio_desempen(db, student_id)

    ultimos = db.query(AttemptHistory).filter(
        AttemptHistory.student_id == student_id
    ).order_by(AttemptHistory.fecha.desc()).limit(5).all()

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
    student_id: Optional[str] = Query(None),
    user: AccountUser = Depends(require_sesion),
    db: Session = Depends(get_db)
):
    """
    Estadísticas completas del estudiante de la sesión. Docente/admin: ?student_id= de cualquiera.
    """
    estudiante = _estudiante_objetivo(student_id, user, db)
    student_id = estudiante.student_id

    intentos = db.query(AttemptHistory).filter(
        AttemptHistory.student_id == student_id
    ).all()

    logros = db.query(Achievement).filter(
        Achievement.student_id == student_id
    ).all()

    analisis_tendencia = StudentAnalytics.analizar_tendencia(db, student_id)
    patrones = StudentAnalytics.detectar_patrones_error(db, student_id)
    diagnostico = StudentAnalytics.diagnosticar_estudiante(db, student_id)

    return {
        "perfil": StudentProfileResponse.model_validate(estudiante),
        "total_intentos": len(intentos),
        "promedio": StudentAnalytics.calcular_promedio_desempen(db, student_id),
        "tendencia": analisis_tendencia["tendencia"],
        "cambio_reciente": analisis_tendencia["cambio"],
        "errores_frecuentes": patrones["errores_frecuentes"],
        "logros_desbloqueados": len(logros),
        "insignias": [a.tipo_insignia for a in logros],
        "ultimos_intentos": [
            {
                "puntaje": i.puntaje,
                "fecha": i.fecha.isoformat(),
                "tema": i.tema,
                "tiempo": i.tiempo_respuesta,
                "origen": i.origen,
            }
            for i in sorted(intentos, key=lambda x: (x.fecha, x.id), reverse=True)[:5]
        ],
        "diagnostico": diagnostico,
    }



# ============ PANEL DOCENTE ============
# Vista agregada del curso completo, para que el docente no tenga que
# revisar estudiante por estudiante (responde al problema planteado en
# el Cap. I: seguimiento individual difícil en grupos numerosos).

def _resumen_individual(db: Session, student_id: str, intentos_est: Optional[list] = None) -> Optional[dict]:
    """Arma el resumen de un estudiante reutilizando la lógica de analytics.py"""
    estudiante = db.query(StudentProfile).filter(
        StudentProfile.student_id == student_id
    ).first()

    if not estudiante:
        return None

    if intentos_est is None:
        intentos_est = db.query(AttemptHistory).filter(
            AttemptHistory.student_id == student_id
        ).order_by(AttemptHistory.fecha.desc(), AttemptHistory.id.desc()).all()
    else:
        intentos_est = sorted(
            intentos_est,
            key=lambda x: (x.fecha or datetime.min, x.id or 0),
            reverse=True,
        )

    tendencia = StudentAnalytics.analizar_tendencia(db, student_id)
    patrones = StudentAnalytics.detectar_patrones_error(db, student_id)
    promedio = StudentAnalytics.calcular_promedio_desempen(db, student_id)
    perfil_velocidad = StudentAnalytics.analizar_perfil_velocidad(intentos_est)
    total_intentos = len(intentos_est)
    ultimo_puntaje = round(float(intentos_est[0].puntaje), 2) if intentos_est else None

    return {
        "student_id": estudiante.student_id,
        "usuario": auth.usuario_de_student_id(estudiante.student_id),
        "nombre": estudiante.nombre,
        "nivel_actual": estudiante.nivel_actual,
        "intentos": total_intentos,
        "promedio": promedio,
        "ultimo_puntaje": ultimo_puntaje,
        "tendencia": tendencia["tendencia"],
        "racha_dias": estudiante.racha_dias,
        "puntos_totales": estudiante.puntos_totales,
        "errores_frecuentes": patrones["errores_frecuentes"],
        "perfil_velocidad": perfil_velocidad,
        "ultima_interaccion": estudiante.ultima_interaccion.isoformat() if estudiante.ultima_interaccion else None
    }


def _intentos_por_estudiantes(db: Session, ids: list[str]) -> dict[str, list[AttemptHistory]]:
    """Carga en una sola consulta el historial de intentos agrupado por student_id."""
    agrupados: dict[str, list[AttemptHistory]] = {sid: [] for sid in ids}
    if not ids:
        return agrupados
    filas = (
        db.query(AttemptHistory)
        .filter(AttemptHistory.student_id.in_(ids))
        .order_by(AttemptHistory.fecha.desc(), AttemptHistory.id.desc())
        .all()
    )
    for fila in filas:
        agrupados.setdefault(fila.student_id, []).append(fila)
    return agrupados



def _curso_o_error(db: Session, curso_id: int, user: AccountUser) -> Curso:
    """Curso del docente (el admin accede a cualquiera). 404 si no existe, 403 si es de otro docente."""
    curso = db.query(Curso).filter(Curso.id == curso_id).first()
    if not curso:
        raise HTTPException(status_code=404, detail="El curso no existe")
    if user.role != "admin" and curso.docente_id != user.id:
        raise HTTPException(status_code=403, detail="No tienes permiso sobre este curso")
    return curso


def _filas_estudiantes(db: Session, cuentas: list, fechas: Optional[dict] = None) -> list[dict]:
    """Datos de estudiantes (cuentas AccountUser): id, nombre, usuario, cédula, correo, intentos y promedio."""
    from sqlalchemy import func

    ids = [auth.student_id_de_usuario(c.username) for c in cuentas]
    nombres = {
        p.student_id: p.nombre
        for p in db.query(StudentProfile).filter(StudentProfile.student_id.in_(ids)).all()
    } if ids else {}
    stats = {
        sid: (total, promedio)
        for sid, total, promedio in db.query(
            AttemptHistory.student_id, func.count(AttemptHistory.id), func.avg(AttemptHistory.puntaje)
        ).filter(AttemptHistory.student_id.in_(ids)).group_by(AttemptHistory.student_id).all()
    } if ids else {}
    filas = []
    for cuenta, sid in zip(cuentas, ids):
        fila = {
            "student_id": sid,
            "nombre": nombres.get(sid) or cuenta.username,
            "usuario": cuenta.username,
            "cedula": cuenta.cedula,
            "correo": cuenta.correo,
            "intentos": stats.get(sid, (0, 0))[0],
            "promedio": round(float(stats.get(sid, (0, 0))[1] or 0), 2),
        }
        if fechas is not None:
            fecha = fechas.get(sid)
            fila["fecha_matricula"] = fecha.isoformat() if fecha else None
        filas.append(fila)
    return filas


def _cuentas_de_ids(db: Session, ids: list[str]) -> list:
    usuarios = [u for u in (auth.usuario_de_student_id(i) for i in ids) if u]
    if not usuarios:
        return []
    return db.query(AccountUser).filter(
        AccountUser.role == "estudiante", AccountUser.username.in_(usuarios)
    ).order_by(AccountUser.username).all()


@app.get("/docente/estudiantes")
def listar_estudiantes(
    curso_id: Optional[int] = Query(None, description="Solo los estudiantes matriculados en este curso"),
    user: AccountUser = Depends(require_docente), db: Session = Depends(get_db),
):
    """Estudiantes con cuenta registrada: id, nombre, usuario, cédula, correo, intentos y promedio.
    Un docente solo ve estudiantes matriculados en sus cursos; el admin ve todos."""
    if curso_id is not None:
        _curso_o_error(db, curso_id, user)
        cuentas = _cuentas_de_ids(db, cursos_svc.ids_matriculados(db, curso_id))
    elif user.role == "admin":
        cuentas = db.query(AccountUser).filter(AccountUser.role == "estudiante").order_by(AccountUser.username).all()
    else:
        cuentas = _cuentas_de_ids(db, sorted(_ids_estudiantes_de_docente(db, user.id)))
    return _filas_estudiantes(db, cuentas)


@app.post("/docente/estudiantes/{student_id}/reset-password")
def restablecer_password_estudiante(
    student_id: str,
    user: AccountUser = Depends(require_docente),
    db: Session = Depends(get_db),
):
    """Genera una contraseña temporal para un estudiante bloqueado, obliga a cambiarla
    al iniciar sesión y revoca sus sesiones activas. Solo admin o docente dueño de un curso
    donde el estudiante esté matriculado."""
    username = auth.usuario_de_student_id(student_id)
    cuenta = (
        db.query(AccountUser)
        .filter(AccountUser.username == username, AccountUser.role == "estudiante")
        .first()
        if username
        else None
    )
    if not cuenta:
        raise HTTPException(status_code=404, detail="Estudiante no encontrado")
    if user.role != "admin" and student_id not in _ids_estudiantes_de_docente(db, user.id):
        raise HTTPException(
            status_code=403,
            detail="No tienes permiso para restablecer la contraseña de este estudiante",
        )

    password_temporal = estudiantes_carga.generar_password()
    cuenta.password_hash, cuenta.password_salt = auth.create_password(password_temporal)
    cuenta.debe_cambiar_password = True
    auth.revoke_user_sessions(db, cuenta.id, commit=False)
    db.commit()
    return {
        "student_id": student_id,
        "usuario": cuenta.username,
        "password_temporal": password_temporal,
        "debe_cambiar_password": True,
    }



def _ids_objetivo(db: Session, user: AccountUser, student_ids: Optional[str], curso_id: Optional[int]) -> list[str]:
    """student_id a analizar: los indicados (si hay), acotados a la matrícula del curso (si hay `curso_id`)
    o a los cursos del docente; el admin accede a todos los perfiles."""
    ids = [s.strip() for s in student_ids.split(",") if s.strip()] if student_ids else None
    if curso_id is not None:
        _curso_o_error(db, curso_id, user)
        matriculados = cursos_svc.ids_matriculados(db, curso_id)
        return [i for i in ids if i in matriculados] if ids is not None else matriculados
    if user.role != "admin":
        permitidos = _ids_estudiantes_de_docente(db, user.id)
        return [i for i in ids if i in permitidos] if ids is not None else sorted(permitidos)
    return ids if ids is not None else [e.student_id for e in db.query(StudentProfile).all()]


@app.get("/docente/resumen-curso")
def resumen_curso(
    student_ids: Optional[str] = Query(
        None,
        description="Lista de student_id separados por coma. Si se omite, se usan todos los estudiantes registrados."
    ),
    curso_id: Optional[int] = Query(None, description="Limita el resumen a los estudiantes matriculados en este curso"),
    user: AccountUser = Depends(require_docente),
    db: Session = Depends(get_db)
):
    """
    Vista agregada para el docente: resumen de todos los estudiantes de un curso.
    Ejemplo: GET /docente/resumen-curso?student_ids=A01,A02,A03
    Sin parámetro, devuelve a todos los estudiantes que existen en la base de datos.
    """
    ids = _ids_objetivo(db, user, student_ids, curso_id)
    intentos_por_est = _intentos_por_estudiantes(db, ids)

    resumenes = [
        r for r in (_resumen_individual(db, sid, intentos_por_est.get(sid, [])) for sid in ids)
        if r is not None
    ]

    diagnostico_curso = StudentAnalytics.analizar_curso(resumenes, intentos_por_est)
    promedio_curso = diagnostico_curso["promedio_curso"]

    return {
        "total_estudiantes": len(resumenes),
        "promedio_curso": promedio_curso,
        "estudiantes": sorted(resumenes, key=lambda r: (r["intentos"] == 0, r["promedio"])),
        "diagnostico_curso": {
            "estudiantes_evaluados": diagnostico_curso["estudiantes_evaluados"],
            "estudiantes_sin_intentos": diagnostico_curso["estudiantes_sin_intentos"],
            "dominio_temas": diagnostico_curso["dominio_temas"],
            "grupos_refuerzo": diagnostico_curso["grupos_refuerzo"],
            "participacion": diagnostico_curso["participacion"],
            "destacados": diagnostico_curso["destacados"],
            "recomendaciones_docente": diagnostico_curso["recomendaciones_docente"],
        },
    }


@app.get("/docente/alertas")
def alertas_curso(
    student_ids: Optional[str] = Query(
        None,
        description="Lista de student_id separados por coma. Si se omite, se usan todos los estudiantes registrados."
    ),
    umbral_promedio: float = Query(60.0, description="Promedio mínimo antes de generar alerta"),
    curso_id: Optional[int] = Query(None, description="Limita las alertas a los estudiantes matriculados en este curso"),
    user: AccountUser = Depends(require_docente),
    db: Session = Depends(get_db)
):
    """
    Devuelve estudiantes que necesitan atención prioritaria con severidad compuesta,
    motivos específicos y acción sugerida. Separa estudiantes sin intentos en `estudiantes_sin_actividad`.
    """
    ids = _ids_objetivo(db, user, student_ids, curso_id)
    intentos_por_est = _intentos_por_estudiantes(db, ids)

    resumenes = [
        r for r in (_resumen_individual(db, sid, intentos_por_est.get(sid, [])) for sid in ids)
        if r is not None
    ]

    alertas = []
    sin_actividad = []
    for r in resumenes:
        intentos_est = intentos_por_est.get(r["student_id"], [])
        errores_det = StudentAnalytics.analizar_errores_detallado(intentos_est)
        perfil_vel = r.get("perfil_velocidad") or StudentAnalytics.analizar_perfil_velocidad(intentos_est)
        evaluacion = StudentAnalytics.evaluar_riesgo_estudiante(
            r, intentos_est, errores_det, perfil_vel, umbral_promedio=umbral_promedio
        )
        if not evaluacion:
            continue
        item = {
            **r,
            "tipo_alerta": evaluacion["tipo"],
            "severidad": evaluacion["severidad"],
            "puntaje_riesgo": evaluacion["puntaje_riesgo"],
            "motivos": evaluacion["motivos"],
            "razones": evaluacion["razones"],
            "accion_sugerida": evaluacion["accion_sugerida"],
            "perfil_velocidad": perfil_vel,
        }
        if evaluacion["tipo"] == "sin_actividad":
            sin_actividad.append(item)
        else:
            alertas.append(item)

    alertas.sort(key=lambda a: (-a["puntaje_riesgo"], a["promedio"]))

    return {
        "total_alertas": len(alertas),
        "umbral_promedio": umbral_promedio,
        "estudiantes_en_riesgo": alertas,
        "estudiantes_sin_actividad": sin_actividad,
        "resumen_severidad": {
            "alta": sum(1 for a in alertas if a["severidad"] == "alta"),
            "media": sum(1 for a in alertas if a["severidad"] == "media"),
            "baja": sum(1 for a in alertas if a["severidad"] == "baja"),
        },
    }



# ============ ADMINISTRACIÓN DE CUENTAS DOCENTE/ADMIN ============

@app.post("/admin/docentes", response_model=DocenteResponse, dependencies=[Depends(require_admin)])
def crear_docente(request: CrearDocenteRequest, db: Session = Depends(get_db)):
    """Admin crea una cuenta nueva de docente o admin."""
    username = request.username.strip()
    if not username:
        raise HTTPException(status_code=422, detail="El nombre de usuario es obligatorio")
    if db.query(AccountUser).filter(func.lower(AccountUser.username) == username.lower()).first():
        raise HTTPException(status_code=409, detail="Username already exists")

    password_hash, password_salt = auth.create_password(request.password)
    user = AccountUser(
        username=username,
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
    """Admin lista todas las cuentas de docente/admin (los estudiantes no aparecen acá)."""
    return db.query(AccountUser).filter(AccountUser.role.in_(["docente", "admin"])).all()


@app.patch("/admin/docentes/{user_id}", response_model=DocenteResponse)
def actualizar_docente(
    user_id: int,
    request: ActualizarDocenteRequest,
    admin: AccountUser = Depends(require_admin),
    db: Session = Depends(get_db)
):
    """Admin activa/desactiva una cuenta de docente o admin. No puede desactivarse si es el único admin activo."""
    user = db.query(AccountUser).filter(
        AccountUser.id == user_id,
        AccountUser.role.in_(["docente", "admin"]),
    ).first()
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
    if request.activo is False:
        auth.revoke_user_sessions(db, user.id, commit=False)
    db.commit()
    db.refresh(user)
    return user



# ============ INTEGRACIONES CON PLATAFORMAS (admin; apagadas por defecto) ============
# Cada plataforma tiene un flag en AppConfig (`integracion_<plataforma>_habilitada`, false por defecto).
# Un webhook de una plataforma deshabilitada responde 403 ANTES de validar el token (así no se
# distingue si el token era bueno); luego se exige un token de integración (header X-Role-Token) y,
# por último, se valida el payload. El estudiante se identifica por `usuario` o `cedula`.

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


def _requiere_plataforma(plataforma: str):
    def dependencia(db: Session = Depends(get_db)) -> None:
        if not integraciones.esta_habilitada(db, plataforma):
            nombre = integraciones.PLATAFORMAS[plataforma]["nombre"]
            raise HTTPException(status_code=403, detail=f"La integración con {nombre} está deshabilitada")
    return dependencia


@app.get("/admin/integraciones", dependencies=[Depends(require_admin)])
def listar_integraciones(db: Session = Depends(get_db)):
    """Plataformas soportadas, si están habilitadas, su endpoint y un ejemplo de payload."""
    return [integraciones.describir(db, p) for p in integraciones.PLATAFORMAS]


@app.put("/admin/integraciones/{plataforma}", dependencies=[Depends(require_admin)])
def actualizar_integracion(plataforma: str, request: IntegracionToggleRequest, db: Session = Depends(get_db)):
    """Habilita o deshabilita una plataforma."""
    if plataforma not in integraciones.PLATAFORMAS:
        raise HTTPException(status_code=404, detail="Plataforma no soportada")
    integraciones.definir_habilitada(db, plataforma, request.habilitada)
    return integraciones.describir(db, plataforma)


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
            revocado=bool(t.revocado), expirado=t.expira_en < ahora,
        )
        for t in db.query(IntegrationToken).all()
    ]


@app.patch("/admin/integraciones/tokens/{token_id}", dependencies=[Depends(require_admin)])
def actualizar_integration_token(
    token_id: int, request: ActualizarIntegrationTokenRequest, db: Session = Depends(get_db)
):
    """Admin revoca un token de integración. La revocación es definitiva: para volver a
    integrar se crea un token nuevo (un token filtrado no debe poder reactivarse)."""
    if not request.revocado:
        raise HTTPException(
            status_code=422,
            detail="Un token revocado no se puede reactivar; crea uno nuevo.",
        )
    if not auth.revoke_integration_token(db, token_id):
        raise HTTPException(status_code=404, detail="Token not found")
    return {"detail": "token revocado"}


def _intento_desde_webhook(
    db: Session, plataforma: str, request, score: float, tiempo: Optional[float], errores: Optional[list],
    materia: Optional[str], tema: Optional[str],
) -> dict:
    """Identifica al estudiante (usuario o cédula) y crea el intento por el pipeline común, con
    `origen = plataforma`. Estudiante desconocido: 422."""
    cuenta = integraciones.buscar_estudiante(db, request.usuario, request.cedula)
    if cuenta is None:
        raise HTTPException(
            status_code=422, detail="No se encontró ningún estudiante con el usuario o la cédula indicados"
        )
    perfil = _perfil_estudiante(db, cuenta)
    intento = StudentAttemptRequest(
        student_id=perfil.student_id, nombre=perfil.nombre, puntaje=score, tiempo_respuesta=tiempo,
        errores=errores, tema=tema or materia or "General", materia=materia or tema,
        external_event_id=f"{plataforma}:{request.event_id}" if request.event_id else None,
    )
    feedback = _procesar_intento_con_idempotencia(intento, db, origen=plataforma)
    return {
        **feedback.model_dump(), "plataforma": plataforma, "origen": plataforma,
        "student_id": perfil.student_id, "usuario": cuenta.username,
    }


@app.post(
    "/integraciones/kahoot/webhook",
    dependencies=[Depends(_requiere_plataforma("kahoot")), Depends(require_integracion)],
)
def procesar_kahoot_webhook(request: KahootWebhookRequest, db: Session = Depends(get_db)):
    """Webhook JSON para Kahoot: `{usuario|cedula, score, materia?, tema?, time_spent?, errors?, event_id?}`."""
    return _intento_desde_webhook(
        db, "kahoot", request, request.score, request.time_spent, request.errors, request.materia, request.tema
    )


@app.post(
    "/integraciones/quizizz/webhook",
    dependencies=[Depends(_requiere_plataforma("quizizz")), Depends(require_integracion)],
)
def procesar_quizizz_webhook(request: QuizizzWebhookRequest, db: Session = Depends(get_db)):
    """Webhook JSON para Quizizz: `{usuario|cedula, score, materia?, tema?, time_spent?, errors?, event_id?}`."""
    return _intento_desde_webhook(
        db, "quizizz", request, request.score, request.time_spent, request.errors, request.materia, request.tema
    )


@app.post(
    "/integraciones/classcraft/resultado",
    dependencies=[Depends(_requiere_plataforma("classcraft")), Depends(require_integracion)],
)
def procesar_classcraft(request: ClasscraftWebhookRequest, db: Session = Depends(get_db)):
    """Resultado de Classcraft: `{usuario|cedula, score, topic, event_id?}`."""
    return _intento_desde_webhook(db, "classcraft", request, request.score, None, None, None, request.topic)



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
        ai_system_prompt=engine.system_prompt_custom or None,
        ai_system_prompt_default=DEFAULT_SYSTEM_PROMPT,
        ai_system_prompt_efectivo=engine.system_prompt,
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
        _set("ai_base_url", request.ai_base_url.strip())
    if request.ai_system_prompt is not None:
        _set("ai_system_prompt", request.ai_system_prompt.strip())

    if request.api_key:
        proveedor_actual = (request.ai_provider or get_ai_engine(db).provider).lower()
        clave_api_key = _CLAVE_API_KEY_POR_PROVEEDOR.get(proveedor_actual, "ai_api_key")
        _set(clave_api_key, request.api_key)

    db.commit()
    return obtener_config_llm(db)



# ============ PERÍODOS ACADÉMICOS ============

def _periodo_o_404(db: Session, periodo_id: int) -> PeriodoAcademico:
    periodo = db.query(PeriodoAcademico).filter(PeriodoAcademico.id == periodo_id).first()
    if not periodo:
        raise HTTPException(status_code=404, detail="El período académico no existe")
    return periodo


def _listar_periodos_respuesta(db: Session, *, incluir_cerrados: bool) -> dict:
    q = db.query(PeriodoAcademico)
    if not incluir_cerrados:
        q = q.filter(PeriodoAcademico.activo.is_(True))
    lista = q.order_by(
        PeriodoAcademico.es_vigente.desc(),
        PeriodoAcademico.activo.desc(),
        PeriodoAcademico.id.desc(),
    ).all()
    vigente = periodos_svc.obtener_vigente(db)
    return {
        "periodos": periodos_svc.serializar(db, lista),
        "vigente_id": vigente.id if vigente else None,
    }


@app.get("/periodos", dependencies=[Depends(require_docente)])
def listar_periodos(
    incluir_cerrados: bool = Query(False),
    db: Session = Depends(get_db),
):
    """Períodos académicos visibles para docentes y admins (por defecto solo activos)."""
    return _listar_periodos_respuesta(db, incluir_cerrados=incluir_cerrados)


@app.get("/admin/periodos", dependencies=[Depends(require_admin)])
def listar_periodos_admin(
    incluir_cerrados: bool = Query(True),
    db: Session = Depends(get_db),
):
    """Admin lista todos los períodos académicos (activos y cerrados) más `vigente_id`."""
    return _listar_periodos_respuesta(db, incluir_cerrados=incluir_cerrados)


@app.post("/admin/periodos", status_code=201, dependencies=[Depends(require_admin)])
def crear_periodo(request: CrearPeriodoRequest, db: Session = Depends(get_db)):
    """Admin crea un período académico. Si es el primero activo o pide `es_vigente=True`, queda vigente."""
    error = periodos_svc.validar_datos(request.nombre, request.fecha_inicio, request.fecha_fin)
    if error:
        raise HTTPException(status_code=400, detail=error)
    nombre = request.nombre.strip()
    if periodos_svc.buscar_por_nombre(db, nombre) is not None:
        raise HTTPException(status_code=409, detail="Ya existe un período académico con ese nombre")

    hay_activos = db.query(PeriodoAcademico.id).filter(PeriodoAcademico.activo.is_(True)).first() is not None
    debe_ser_vigente = bool(request.es_vigente) or not hay_activos

    periodo = PeriodoAcademico(
        nombre=nombre,
        fecha_inicio=periodos_svc.limpiar_fecha(request.fecha_inicio),
        fecha_fin=periodos_svc.limpiar_fecha(request.fecha_fin),
        es_vigente=False,
        activo=True,
    )
    db.add(periodo)
    db.flush()
    if debe_ser_vigente:
        periodos_svc.marcar_vigente(db, periodo, commit=False)
    db.commit()
    db.refresh(periodo)
    return periodos_svc.serializar(db, [periodo])[0]


@app.put("/admin/periodos/{periodo_id}", dependencies=[Depends(require_admin)])
def actualizar_periodo(
    periodo_id: int,
    request: ActualizarPeriodoRequest,
    db: Session = Depends(get_db),
):
    """Admin actualiza un período académico. Si cambia el nombre, sincroniza `Curso.periodo` en los cursos vinculados."""
    periodo = _periodo_o_404(db, periodo_id)
    campos = request.model_fields_set

    nuevo_nombre = request.nombre if "nombre" in campos and request.nombre is not None else periodo.nombre
    nueva_fecha_inicio = request.fecha_inicio if "fecha_inicio" in campos else periodo.fecha_inicio
    nueva_fecha_fin = request.fecha_fin if "fecha_fin" in campos else periodo.fecha_fin

    error = periodos_svc.validar_datos(nuevo_nombre, nueva_fecha_inicio, nueva_fecha_fin)
    if error:
        raise HTTPException(status_code=400, detail=error)

    nuevo_nombre_limpio = nuevo_nombre.strip()
    if periodos_svc.buscar_por_nombre(db, nuevo_nombre_limpio, excluir_id=periodo.id) is not None:
        raise HTTPException(status_code=409, detail="Ya existe un período académico con ese nombre")

    nuevo_activo = bool(request.activo) if ("activo" in campos and request.activo is not None) else bool(periodo.activo)
    nuevo_vigente = (
        bool(request.es_vigente)
        if ("es_vigente" in campos and request.es_vigente is not None)
        else bool(periodo.es_vigente)
    )
    if nuevo_vigente and not nuevo_activo:
        if "es_vigente" in campos and request.es_vigente is True:
            raise HTTPException(status_code=400, detail="Un período cerrado no puede ser vigente")
        nuevo_vigente = False

    nombre_anterior = periodo.nombre
    periodo.nombre = nuevo_nombre_limpio
    periodo.fecha_inicio = periodos_svc.limpiar_fecha(nueva_fecha_inicio)
    periodo.fecha_fin = periodos_svc.limpiar_fecha(nueva_fecha_fin)
    periodo.activo = nuevo_activo

    if nuevo_vigente:
        periodos_svc.marcar_vigente(db, periodo, commit=False)
    else:
        periodo.es_vigente = False

    if periodo.nombre != nombre_anterior:
        db.query(Curso).filter(Curso.periodo_id == periodo.id).update(
            {Curso.periodo: periodo.nombre}, synchronize_session="fetch"
        )

    db.commit()
    db.refresh(periodo)
    return periodos_svc.serializar(db, [periodo])[0]


@app.post("/admin/periodos/{periodo_id}/vigente", dependencies=[Depends(require_admin)])
def marcar_periodo_vigente(periodo_id: int, db: Session = Depends(get_db)):
    """Marca el período como vigente y activo, apagando `es_vigente` en todos los demás."""
    periodo = _periodo_o_404(db, periodo_id)
    periodos_svc.marcar_vigente(db, periodo)
    db.refresh(periodo)
    return periodos_svc.serializar(db, [periodo])[0]


@app.post("/admin/periodos/{periodo_id}/cerrar", dependencies=[Depends(require_admin)])
def cerrar_periodo(periodo_id: int, db: Session = Depends(get_db)):
    """Cierra el período (`activo = false`, `es_vigente = false`)."""
    periodo = _periodo_o_404(db, periodo_id)
    periodo.activo = False
    periodo.es_vigente = False
    db.commit()
    db.refresh(periodo)
    return periodos_svc.serializar(db, [periodo])[0]


@app.post("/admin/periodos/{periodo_id}/reabrir", dependencies=[Depends(require_admin)])
def reabrir_periodo(periodo_id: int, db: Session = Depends(get_db)):
    """Reabre un período cerrado (`activo = true`)."""
    periodo = _periodo_o_404(db, periodo_id)
    periodo.activo = True
    db.commit()
    db.refresh(periodo)
    return periodos_svc.serializar(db, [periodo])[0]



# ============ CURSOS Y MATRÍCULAS ============

def _resolver_docente(db: Session, docente_id: int) -> AccountUser:
    """Cuenta a la que se asigna un curso: debe existir, estar activa y ser docente (o admin)."""
    u = db.query(AccountUser).filter(AccountUser.id == docente_id).first()
    if not u or u.role not in ("docente", "admin") or not u.activo:
        raise HTTPException(status_code=422, detail="El usuario indicado no es un docente")
    return u


def _resolver_periodo_curso(
    db: Session,
    periodo_id: int,
    *,
    permitir_cerrado_id: Optional[int] = None,
) -> PeriodoAcademico:
    """Obtiene un período académico para asignar a un curso. 404 si no existe, 409 si está cerrado."""
    periodo = db.query(PeriodoAcademico).filter(PeriodoAcademico.id == periodo_id).first()
    if not periodo:
        raise HTTPException(status_code=404, detail="El período académico no existe")
    if not periodo.activo and (permitir_cerrado_id is None or periodo.id != permitir_cerrado_id):
        raise HTTPException(status_code=409, detail="El período académico está cerrado")
    return periodo


def _curso_serializado(db: Session, curso: Curso) -> dict:
    return cursos_svc.serializar(db, [curso])[0]


@app.get("/docente/cursos")
def listar_cursos(
    incluir_archivados: bool = Query(True),
    periodo_id: Optional[int] = Query(None),
    user: AccountUser = Depends(require_docente), db: Session = Depends(get_db),
):
    """Cursos propios (el admin ve todos). Los archivados llevan `activo: false`."""
    q = db.query(Curso)
    if user.role != "admin":
        q = q.filter(Curso.docente_id == user.id)
    if not incluir_archivados:
        q = q.filter(Curso.activo.is_(True))
    if periodo_id is not None:
        q = q.filter(Curso.periodo_id == periodo_id)
    return cursos_svc.serializar(db, q.order_by(Curso.activo.desc(), Curso.creado_en.desc(), Curso.id.desc()).all())


@app.post("/docente/cursos", status_code=201)
def crear_curso(request: CursoIn, user: AccountUser = Depends(require_docente), db: Session = Depends(get_db)):
    """Crea un curso con un código de inscripción nuevo. Solo el admin puede indicar `docente_id`
    (si no, el curso queda a nombre de quien lo crea)."""
    error = cursos_svc.validar_datos(
        request.nombre, request.paralelo, None if request.periodo_id is not None else request.periodo
    )
    if error:
        raise HTTPException(status_code=422, detail=error)
    docente_id = user.id
    if request.docente_id is not None and request.docente_id != user.id:
        if user.role != "admin":
            raise HTTPException(status_code=403, detail="Solo un admin puede asignar el curso a otro docente")
        docente_id = _resolver_docente(db, request.docente_id).id

    periodo_id: Optional[int] = None
    periodo_nombre = cursos_svc.limpiar(request.periodo)
    if request.periodo_id is not None:
        periodo_obj = _resolver_periodo_curso(db, request.periodo_id)
        periodo_id = periodo_obj.id
        periodo_nombre = periodo_obj.nombre
    elif periodo_nombre:
        coincidencia = periodos_svc.buscar_por_nombre(db, periodo_nombre)
        if coincidencia and coincidencia.activo:
            periodo_id = coincidencia.id
            periodo_nombre = coincidencia.nombre

    curso = Curso(
        nombre=request.nombre.strip(), paralelo=cursos_svc.limpiar(request.paralelo),
        periodo=periodo_nombre, periodo_id=periodo_id, docente_id=docente_id, activo=True,
        codigo_inscripcion=cursos_svc.generar_codigo_unico(db),
    )
    db.add(curso)
    db.commit()
    db.refresh(curso)
    return _curso_serializado(db, curso)


@app.get("/docente/cursos/{curso_id}")
def obtener_curso(curso_id: int, user: AccountUser = Depends(require_docente), db: Session = Depends(get_db)):
    return _curso_serializado(db, _curso_o_error(db, curso_id, user))


@app.put("/docente/cursos/{curso_id}")
def actualizar_curso(
    curso_id: int, request: CursoIn, user: AccountUser = Depends(require_docente), db: Session = Depends(get_db)
):
    """Actualiza nombre/paralelo/período (los campos omitidos no cambian). El admin puede reasignar `docente_id`."""
    curso = _curso_o_error(db, curso_id, user)
    campos = request.model_fields_set
    nombre = request.nombre if "nombre" in campos and request.nombre is not None else curso.nombre
    paralelo = request.paralelo if "paralelo" in campos else curso.paralelo

    nuevo_periodo_id = curso.periodo_id
    nuevo_periodo = curso.periodo
    if "periodo_id" in campos:
        if request.periodo_id is not None:
            periodo_obj = _resolver_periodo_curso(db, request.periodo_id, permitir_cerrado_id=curso.periodo_id)
            nuevo_periodo_id = periodo_obj.id
            nuevo_periodo = periodo_obj.nombre
        else:
            nuevo_periodo_id = None
            nuevo_periodo = cursos_svc.limpiar(request.periodo) if "periodo" in campos else None
    elif "periodo" in campos:
        nuevo_periodo = cursos_svc.limpiar(request.periodo)
        if nuevo_periodo:
            coincidencia = periodos_svc.buscar_por_nombre(db, nuevo_periodo)
            if coincidencia and coincidencia.activo:
                nuevo_periodo_id = coincidencia.id
                nuevo_periodo = coincidencia.nombre
            else:
                nuevo_periodo_id = None
        else:
            nuevo_periodo_id = None

    error = cursos_svc.validar_datos(nombre, paralelo, nuevo_periodo)
    if error:
        raise HTTPException(status_code=422, detail=error)
    if "docente_id" in campos and request.docente_id != curso.docente_id:
        if user.role != "admin":
            raise HTTPException(status_code=403, detail="Solo un admin puede cambiar el docente del curso")
        curso.docente_id = _resolver_docente(db, request.docente_id).id if request.docente_id is not None else None
    if "activo" in campos and request.activo is not None:
        curso.activo = bool(request.activo)
    curso.nombre = nombre.strip()
    curso.paralelo = cursos_svc.limpiar(paralelo)
    curso.periodo = cursos_svc.limpiar(nuevo_periodo)
    curso.periodo_id = nuevo_periodo_id
    db.commit()
    db.refresh(curso)
    return _curso_serializado(db, curso)


@app.delete("/docente/cursos/{curso_id}")
def archivar_curso(curso_id: int, user: AccountUser = Depends(require_docente), db: Session = Depends(get_db)):
    """Archiva el curso (`activo = false`): no se borra nada, pero ya no admite matrículas ni partidas nuevas."""
    curso = _curso_o_error(db, curso_id, user)
    curso.activo = False
    db.commit()
    return {"detail": "Curso archivado"}


@app.post("/docente/cursos/{curso_id}/restaurar")
def restaurar_curso(curso_id: int, user: AccountUser = Depends(require_docente), db: Session = Depends(get_db)):
    """Restaura un curso archivado (`activo = true`)."""
    curso = _curso_o_error(db, curso_id, user)
    curso.activo = True
    db.commit()
    db.refresh(curso)
    return _curso_serializado(db, curso)


@app.post("/docente/cursos/{curso_id}/regenerar-codigo")
def regenerar_codigo_curso(curso_id: int, user: AccountUser = Depends(require_docente), db: Session = Depends(get_db)):
    """Cambia el código de inscripción (el anterior deja de funcionar; los matriculados siguen igual)."""
    curso = _curso_o_error(db, curso_id, user)
    curso.codigo_inscripcion = cursos_svc.generar_codigo_unico(db)
    db.commit()
    db.refresh(curso)
    return _curso_serializado(db, curso)


@app.get("/docente/cursos/{curso_id}/estudiantes")
def estudiantes_del_curso(curso_id: int, user: AccountUser = Depends(require_docente), db: Session = Depends(get_db)):
    """Estudiantes matriculados: nombre, usuario, cédula, correo, intentos, promedio y fecha de matrícula."""
    _curso_o_error(db, curso_id, user)
    fechas = {m.student_id: m.fecha for m in db.query(Matricula).filter(Matricula.curso_id == curso_id).all()}
    return _filas_estudiantes(db, _cuentas_de_ids(db, list(fechas)), fechas)


@app.delete("/docente/cursos/{curso_id}/estudiantes/{student_id}")
def desmatricular_estudiante(
    curso_id: int, student_id: str, user: AccountUser = Depends(require_docente), db: Session = Depends(get_db)
):
    """Quita la matrícula (la cuenta y su progreso no se tocan)."""
    _curso_o_error(db, curso_id, user)
    m = db.query(Matricula).filter(Matricula.curso_id == curso_id, Matricula.student_id == student_id).first()
    if not m:
        raise HTTPException(status_code=404, detail="El estudiante no está matriculado en este curso")
    db.delete(m)
    db.commit()
    return {"detail": "Estudiante desmatriculado"}


@app.get("/docente/cursos/{curso_id}/estudiantes/plantilla")
def plantilla_estudiantes(curso_id: int, user: AccountUser = Depends(require_docente), db: Session = Depends(get_db)):
    """Plantilla .xlsx (hojas «Estudiantes» e «Instrucciones») para la carga masiva de estudiantes."""
    _curso_o_error(db, curso_id, user)
    return Response(
        content=estudiantes_carga.construir_plantilla(), media_type=estudiantes_carga.XLSX_MIME,
        headers={"Content-Disposition": 'attachment; filename="plantilla_estudiantes.xlsx"'},
    )


@app.post("/docente/cursos/{curso_id}/estudiantes/carga")
def carga_estudiantes(
    curso_id: int, archivo: UploadFile = File(...),
    user: AccountUser = Depends(require_docente), db: Session = Depends(get_db),
):
    """Carga masiva de estudiantes (.xlsx o .csv). Valida cada fila: las válidas se procesan y las demás se
    reportan en `errores` (fila = número de fila del archivo). Los estudiantes nuevos reciben cuenta y contraseña
    temporal; las credenciales se bajan UNA vez con `credenciales_id` (GET /docente/cargas-estudiantes/{id}/credenciales)."""
    curso = _curso_o_error(db, curso_id, user)
    if not curso.activo:
        raise HTTPException(status_code=409, detail="El curso está archivado")
    contenido = archivo.file.read(estudiantes_carga.MAX_BYTES + 1)
    try:
        filas = estudiantes_carga.leer_filas(archivo.filename or "", contenido)
        reporte = estudiantes_carga.procesar(db, curso, filas)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    credenciales = reporte.pop("_credenciales")
    reporte["credenciales_id"] = estudiantes_carga.guardar_credenciales(user.id, credenciales) if credenciales else None
    return reporte


@app.get("/docente/cargas-estudiantes/{credenciales_id}/credenciales")
def descargar_credenciales(credenciales_id: str, user: AccountUser = Depends(require_docente)):
    """Credenciales temporales de una carga, en .xlsx. Se entregan una sola vez, vencen a los 30 minutos
    y solo las puede bajar quien hizo la carga."""
    filas = estudiantes_carga.tomar_credenciales(credenciales_id, user.id)
    if filas is None:
        raise HTTPException(
            status_code=404,
            detail="Las credenciales ya no están disponibles (se descargan una sola vez y vencen a los 30 minutos)",
        )
    return Response(
        content=estudiantes_carga.construir_credenciales(filas), media_type=estudiantes_carga.XLSX_MIME,
        headers={"Content-Disposition": 'attachment; filename="credenciales_estudiantes.xlsx"'},
    )


@app.post("/estudiante/cursos/unirse")
def unirse_a_curso(
    request: UnirseCursoRequest, user: AccountUser = Depends(require_estudiante), db: Session = Depends(get_db)
):
    """Matricula al estudiante con el código del curso (sin distinguir mayúsculas). Idempotente."""
    curso = cursos_svc.buscar_por_codigo(db, request.codigo)
    if curso is None:
        raise HTTPException(status_code=404, detail="El código de curso no es válido")
    if not curso.activo:
        raise HTTPException(status_code=409, detail="Este curso ya no está activo")
    nuevo = cursos_svc.matricular(db, curso.id, auth.student_id_de_usuario(user.username))
    docente = _username_docente(db, curso.docente_id)
    return {"curso": {**cursos_svc.resumen(curso), "periodo": curso.periodo, "docente": docente}, "ya_matriculado": not nuevo}


@app.get("/estudiante/cursos")
def mis_cursos(user: AccountUser = Depends(require_estudiante), db: Session = Depends(get_db)):
    """Cursos en los que está matriculado el estudiante de la sesión."""
    filas = db.query(Curso, Matricula.fecha).join(Matricula, Matricula.curso_id == Curso.id).filter(
        Matricula.student_id == auth.student_id_de_usuario(user.username)
    ).order_by(Matricula.fecha.desc()).all()
    docentes = {u.id: u.username for u in db.query(AccountUser).filter(
        AccountUser.id.in_({c.docente_id for c, _ in filas if c.docente_id})).all()} if filas else {}
    return [
        {**cursos_svc.resumen(c), "periodo": c.periodo, "activo": bool(c.activo),
         "docente": docentes.get(c.docente_id), "fecha_matricula": fecha.isoformat() if fecha else None}
        for c, fecha in filas
    ]



# ============ CUESTIONARIOS (docente/admin) ============

def _puede_ver_cuestionario(user: AccountUser, c: Cuestionario) -> bool:
    return user.role == "admin" or bool(c.es_ejemplo) or c.docente_id == user.id


def _cuestionario_o_error(db: Session, cuestionario_id: int, user: AccountUser, *, editar: bool) -> Cuestionario:
    c = db.query(Cuestionario).filter(Cuestionario.id == cuestionario_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="El cuestionario no existe")
    if editar:
        if c.es_ejemplo:
            raise HTTPException(status_code=403, detail="El cuestionario de ejemplo es de solo lectura; duplícalo para editarlo")
        if user.role != "admin" and c.docente_id != user.id:
            raise HTTPException(status_code=403, detail="Solo el autor del cuestionario puede modificarlo")
    elif not _puede_ver_cuestionario(user, c):
        raise HTTPException(status_code=403, detail="No tienes permiso para ver este cuestionario")
    return c


def _validar_o_422(datos: CuestionarioIn) -> tuple[dict, list[dict]]:
    try:
        return cuestionarios.validar_cuestionario(datos)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


def _username_docente(db: Session, docente_id: Optional[int]) -> Optional[str]:
    if docente_id is None:
        return None
    u = db.query(AccountUser).filter(AccountUser.id == docente_id).first()
    return u.username if u else None


@app.get("/docente/cuestionarios")
def listar_cuestionarios(user: AccountUser = Depends(require_docente), db: Session = Depends(get_db)):
    """Cuestionarios propios + los de ejemplo del sistema (el admin ve todos)."""
    q = db.query(Cuestionario)
    if user.role != "admin":
        q = q.filter((Cuestionario.docente_id == user.id) | (Cuestionario.es_ejemplo.is_(True)))
    lista = q.order_by(Cuestionario.es_ejemplo.desc(), Cuestionario.actualizado_en.desc()).all()
    usernames = {u.id: u.username for u in db.query(AccountUser).filter(
        AccountUser.id.in_({c.docente_id for c in lista if c.docente_id})
    ).all()} if lista else {}
    return [cuestionarios.serializar(c, usernames.get(c.docente_id), detalle=False) for c in lista]


@app.post("/docente/cuestionarios", status_code=201)
def crear_cuestionario(
    request: CuestionarioIn, user: AccountUser = Depends(require_docente), db: Session = Depends(get_db)
):
    campos, preguntas = _validar_o_422(request)
    c = Cuestionario(docente_id=user.id, es_ejemplo=False, **campos)
    cuestionarios.reemplazar_preguntas(c, preguntas)
    db.add(c)
    db.commit()
    db.refresh(c)
    return cuestionarios.serializar(c, user.username, detalle=True)


@app.get("/docente/cuestionarios/{cuestionario_id}")
def obtener_cuestionario(
    cuestionario_id: int, user: AccountUser = Depends(require_docente), db: Session = Depends(get_db)
):
    c = _cuestionario_o_error(db, cuestionario_id, user, editar=False)
    return cuestionarios.serializar(c, _username_docente(db, c.docente_id), detalle=True)


@app.put("/docente/cuestionarios/{cuestionario_id}")
def actualizar_cuestionario(
    cuestionario_id: int, request: CuestionarioIn,
    user: AccountUser = Depends(require_docente), db: Session = Depends(get_db),
):
    """Reemplaza los datos y la lista COMPLETA de preguntas. Las partidas ya creadas no cambian
    (guardan su propia copia de las preguntas)."""
    c = _cuestionario_o_error(db, cuestionario_id, user, editar=True)
    campos, preguntas = _validar_o_422(request)
    for nombre, valor in campos.items():
        setattr(c, nombre, valor)
    cuestionarios.reemplazar_preguntas(c, preguntas)
    c.actualizado_en = datetime.utcnow()
    db.commit()
    db.refresh(c)
    return cuestionarios.serializar(c, _username_docente(db, c.docente_id), detalle=True)


@app.delete("/docente/cuestionarios/{cuestionario_id}")
def borrar_cuestionario(
    cuestionario_id: int, user: AccountUser = Depends(require_docente), db: Session = Depends(get_db)
):
    c = _cuestionario_o_error(db, cuestionario_id, user, editar=True)
    db.delete(c)
    db.commit()
    return {"detail": "Cuestionario eliminado"}


@app.post("/docente/cuestionarios/{cuestionario_id}/duplicar", status_code=201)
def duplicar_cuestionario(
    cuestionario_id: int, user: AccountUser = Depends(require_docente), db: Session = Depends(get_db)
):
    """Copia (propia de quien llama) de un cuestionario visible, con título 'Copia de …'."""
    original = _cuestionario_o_error(db, cuestionario_id, user, editar=False)
    copia = Cuestionario(
        titulo=f"Copia de {original.titulo}"[:cuestionarios.MAX_TITULO],
        descripcion=original.descripcion, materia=original.materia,
        docente_id=user.id, es_ejemplo=False,
    )
    cuestionarios.reemplazar_preguntas(copia, cuestionarios.snapshot_preguntas(original))
    db.add(copia)
    db.commit()
    db.refresh(copia)
    return cuestionarios.serializar(copia, user.username, detalle=True)



# ============ JUEGO EN VIVO (tipo Kahoot propio, con WebSockets) ============
# Las preguntas salen de un cuestionario del docente; al crear la partida se congela una
# copia (GameSession.preguntas_json) para que editar el cuestionario no altere partidas pasadas.

# Segundos por pregunta por defecto, gracia del host y TTL de lobbies abandonados en memoria.
TIEMPO_PREGUNTA_DEFECTO = 20
HOST_GRACIA_SEGUNDOS = 120
LOBBY_TTL_SEGUNDOS = 2 * 60 * 60  # 2 horas sin actividad en estado lobby

_ESTADO_PUBLICO = {"lobby": "esperando", "jugando": "en_curso", "terminado": "terminado"}


class JugadorConectado:
    """Estado de un jugador dentro de una sala (en memoria hasta que la partida termina y se
    persiste). Sobrevive a una desconexión (`conectado=False`) para poder reconectarse con
    `token` y para que sus resultados se persistan al terminar la partida."""

    def __init__(self, websocket: WebSocket, apodo: str, student_id: Optional[str]):
        self.websocket = websocket
        self.apodo = apodo
        self.student_id = student_id  # None = invitado; si no, cuenta de estudiante verificada
        self.token = secrets.token_urlsafe(16)  # credencial de reconexión (se manda en "bienvenida")
        self.conectado = True
        self.puntaje_acumulado = 0
        self.aciertos = 0
        self.respondio_actual = False
        self.respuestas: list[dict] = []  # {pregunta_index, opcion_index, correcta, tiempo_ms}
        self.unido_en = datetime.utcnow()
        # Cola de salida propia: cualquier otra tarea que quiera mandarle algo
        # a ESTE jugador encola acá en vez de escribir directo en su WebSocket.
        self.cola: "asyncio.Queue[object]" = asyncio.Queue()
        # Event loop dueño de esta conexión. En producción (un solo worker
        # uvicorn) todas las conexiones comparten el mismo loop, pero
        # `TestClient.websocket_connect()` sin `with` corre cada conexión en su
        # PROPIO hilo con su PROPIO event loop: sin esto, `cola.put_nowait(...)`
        # llamado desde la tarea de otra conexión no despierta a quien está
        # esperando `cola.get()` en el loop original (son loops distintos).
        self.loop = asyncio.get_event_loop()

    @property
    def es_invitado(self) -> bool:
        return self.student_id is None


class SalaEnVivo:
    """Estado de una sala completa: jugadores (conectados o no) y socket del host."""

    def __init__(
        self, preguntas: list, tiempo_por_pregunta: int = TIEMPO_PREGUNTA_DEFECTO,
        permitir_invitados: bool = False, titulo: Optional[str] = None, materia: Optional[str] = None,
    ):
        self.preguntas = preguntas  # snapshot: [{enunciado, opciones, correcta_index, tema}]
        self.permitir_invitados = permitir_invitados
        self.titulo = titulo
        self.materia = materia
        self.host_ws: Optional[WebSocket] = None
        self.host_cola: Optional["asyncio.Queue[object]"] = None
        self.host_loop: Optional[asyncio.AbstractEventLoop] = None
        self.jugadores: list[JugadorConectado] = []
        self.tiempo_por_pregunta = tiempo_por_pregunta
        # Espejo en memoria de `GameSession.estado`/`pregunta_actual_index`.
        # Cada conexión de jugador abre su PROPIA sesión de BD corta al
        # unirse (ver `_abrir_sesion_db`); un `GameSession` leído por esa
        # sesión queda desactualizado en cuanto el host avanza la partida en
        # OTRA sesión. `sala` es el único estado que todas las conexiones de
        # esta partida comparten en vivo, así que es la fuente de verdad
        # para decidir si una respuesta de un jugador es válida ahora mismo.
        self.estado = "lobby"
        self.pregunta_actual_index = 0
        self.preguntas_lanzadas = 0  # cuántas preguntas se llegaron a abrir (denominador del puntaje)
        # True si la pregunta actual ya se cerró (todos respondieron, venció el
        # tiempo o el host forzó el avance). Garantiza que el ranking de cierre
        # se emita UNA sola vez por pregunta, y que las respuestas tardías se ignoren.
        self.ranking_cerrado_actual = False
        self.pregunta_inicio = 0.0  # time.monotonic() del último envío de pregunta
        self.ultima_actividad = time.monotonic()
        self.timer_task: Optional["asyncio.Future"] = None  # vencimiento de la pregunta abierta
        self.gracia_task: Optional["asyncio.Future"] = None  # gracia por host desconectado


# ponytail: estado en memoria de un solo proceso, no sirve para múltiples
# workers/instancias — migrar a Redis/pubsub si se despliega con más de un proceso.
_juegos_en_memoria: dict[str, SalaEnVivo] = {}

# Sentinela encolado para pedirle a la conexión de un jugador que se cierre
# sola (ver `_bucle_conexion`): nunca se cierra el WebSocket de OTRA conexión
# desde una tarea distinta a la suya, porque cada conexión puede correr en su
# propio event loop (ver `JugadorConectado.loop`/`SalaEnVivo.host_loop`).
_CERRAR_CONEXION = object()


def _abrir_sesion_db() -> Session:
    """Sesión de BD nueva y corta, para una operación puntual dentro de un
    WebSocket. `Depends(get_db)` no sirve para esto: ahí correría una sola vez
    por conexión y quedaría abierta mientras se espera el próximo mensaje
    (potencialmente minutos), lo que bloquea a otras sesiones que comparten la
    misma conexión de base en los tests (StaticPool). Respeta
    `dependency_overrides` igual que `Depends(get_db)`, para seguir siendo
    testeable con la misma BD en memoria que usa el resto de la suite."""
    proveedor = app.dependency_overrides.get(get_db, get_db)
    return next(proveedor())


def _obtener_sala(pin: str, sesion: GameSession) -> SalaEnVivo:
    """Sala en memoria del PIN; si no está (reinicio del proceso), se reconstruye desde el snapshot."""
    sala = _juegos_en_memoria.get(pin)
    if sala is None:
        sala = SalaEnVivo(
            json.loads(sesion.preguntas_json or "[]"),
            sesion.tiempo_por_pregunta or TIEMPO_PREGUNTA_DEFECTO,
            bool(sesion.permitir_invitados), sesion.titulo, sesion.materia,
        )
        _juegos_en_memoria[pin] = sala
    return sala


def _purgar_salas_abandonadas() -> int:
    """Elimina de memoria las salas en lobby sin host conectado que superaron LOBBY_TTL_SEGUNDOS."""
    ahora = time.monotonic()
    abandonadas = [
        pin for pin, sala in list(_juegos_en_memoria.items())
        if sala.estado == "lobby"
        and sala.host_ws is None
        and (ahora - sala.ultima_actividad) > LOBBY_TTL_SEGUNDOS
    ]
    for pin in abandonadas:
        sala = _juegos_en_memoria.pop(pin, None)
        if sala is not None:
            _cancelar_tarea(sala.timer_task)
            _cancelar_tarea(sala.gracia_task)
    return len(abandonadas)


def _generar_pin_unico(db: Session) -> str:
    """PIN de 6 dígitos que no exista todavía: el PIN es la clave de GameSession y su
    historial (ranking, respuestas) se conserva, así que nunca se reutiliza."""
    for _ in range(100):
        candidato = f"{secrets.randbelow(1_000_000):06d}"
        if not db.query(GameSession).filter(GameSession.id == candidato).first():
            return candidato
    raise HTTPException(status_code=500, detail="No se pudo generar un PIN único")


def _validar_apodo(db: Session, apodo: str) -> Optional[str]:
    """Devuelve un mensaje de error si el apodo es inválido, o None si es válido."""
    if not apodo:
        return "El apodo no puede estar vacío"
    if len(apodo) > 20:
        return "El apodo es demasiado largo (máximo 20 caracteres)"
    apodo_lower = apodo.lower()
    for fila in db.query(BannedNickname).all():
        if fila.palabra in apodo_lower:
            return "El apodo contiene una palabra no permitida"
    return None



async def _rechazar_ws(websocket: WebSocket, mensaje: str) -> None:
    """Acepta el socket, manda un error legible y cierra con 1008 (así el cliente
    puede mostrar el motivo en vez de ver solo un cierre mudo)."""
    try:
        await websocket.accept()
        await websocket.send_json({"tipo": "error", "mensaje": mensaje})
        await websocket.close(code=1008)
    except Exception:
        pass


async def _bucle_conexion(websocket: WebSocket, cola: "asyncio.Queue[object]", manejar_mensaje) -> None:
    """Único loop por conexión que atiende DOS fuentes a la vez: mensajes
    entrantes del cliente y mensajes salientes que otras tareas encolaron
    (los broadcasts de la sala, vía `cola`). Es la única tarea que hace
    receive/send/close sobre ESTE WebSocket — nunca otra tarea lo toca
    directamente.

    `manejar_mensaje(data)` procesa un mensaje entrante y devuelve False si
    la conexión debe cerrarse después de procesarlo (ej. host manda "terminar").
    """
    receive_task = asyncio.ensure_future(websocket.receive_json())
    get_task = asyncio.ensure_future(cola.get())
    try:
        while True:
            done, _pendientes = await asyncio.wait(
                {receive_task, get_task}, return_when=asyncio.FIRST_COMPLETED
            )
            if get_task in done:
                payload = get_task.result()
                if payload is _CERRAR_CONEXION:
                    return
                try:
                    await websocket.send_json(payload)
                except Exception:
                    return
                get_task = asyncio.ensure_future(cola.get())
            if receive_task in done:
                try:
                    data = receive_task.result()
                except WebSocketDisconnect:
                    return
                except (ValueError, KeyError):
                    try:
                        await websocket.send_json({
                            "tipo": "error",
                            "mensaje": "Formato de mensaje inválido (se esperaba JSON)",
                        })
                    except Exception:
                        return
                    receive_task = asyncio.ensure_future(websocket.receive_json())
                    continue
                except RuntimeError:
                    return
                if not isinstance(data, dict):
                    try:
                        await websocket.send_json({
                            "tipo": "error",
                            "mensaje": "Formato de mensaje inválido (se esperaba un objeto JSON)",
                        })
                    except Exception:
                        return
                    receive_task = asyncio.ensure_future(websocket.receive_json())
                    continue
                seguir = await manejar_mensaje(data)
                if seguir is False:
                    return
                receive_task = asyncio.ensure_future(websocket.receive_json())
    finally:
        receive_task.cancel()
        get_task.cancel()
        try:
            await websocket.close(code=1000)
        except Exception:
            pass


def _encolar(loop: asyncio.AbstractEventLoop, cola: "asyncio.Queue[object]", payload: object) -> None:
    """`put_nowait` en el loop DUEÑO de la cola (`call_soon_threadsafe`): llamado
    directo desde el loop de OTRA conexión no despierta de forma confiable a quien
    espera `cola.get()` en un loop distinto (ver `JugadorConectado.loop`)."""
    try:
        loop.call_soon_threadsafe(cola.put_nowait, payload)
    except RuntimeError:
        pass  # loop ya cerrado: esa conexión murió


def _broadcast_jugadores(sala: SalaEnVivo, payload: dict) -> None:
    """Encola `payload` para cada jugador CONECTADO."""
    for jugador in list(sala.jugadores):
        if jugador.conectado:
            _encolar(jugador.loop, jugador.cola, payload)


def _notificar_host(sala: SalaEnVivo, payload: dict) -> None:
    """Encola `payload` para el host, desde la tarea de un jugador (o
    cualquier otra que no sea la propia tarea del host)."""
    if sala.host_cola is not None and sala.host_loop is not None:
        _encolar(sala.host_loop, sala.host_cola, payload)


async def _enviar_host_directo(host_ws: Optional[WebSocket], payload: dict) -> None:
    """Envío directo al WebSocket del host — solo seguro cuando quien llama
    es la PROPIA tarea del host (ej. reaccionando a su propio comando)."""
    if host_ws is None:
        return
    try:
        await host_ws.send_json(payload)
    except Exception:
        pass


def _cancelar_tarea(tarea: Optional["asyncio.Future"]) -> None:
    """Cancela una tarea (posiblemente de otro loop) sin cancelarse a sí misma."""
    if tarea is None or tarea.done():
        return
    try:
        if tarea is asyncio.current_task():
            return
    except RuntimeError:
        pass
    try:
        tarea.get_loop().call_soon_threadsafe(tarea.cancel)
    except RuntimeError:
        pass



def _ranking_lista(sala: SalaEnVivo) -> list:
    ordenados = sorted(sala.jugadores, key=lambda j: j.puntaje_acumulado, reverse=True)
    return [{"apodo": j.apodo, "puntaje": j.puntaje_acumulado} for j in ordenados]


def _ranking_payload(
    sala: SalaEnVivo, terminada: bool = False, pregunta_index: Optional[int] = None,
    resultados_guardados: Optional[int] = None,
) -> dict:
    payload = {
        "tipo": "ranking",
        "jugadores": _ranking_lista(sala),
        # Campo propio (no pedido explícitamente en el brief) para que el frontend
        # distinga el ranking de fin de partida del ranking de fin de pregunta.
        "terminada": terminada,
    }
    if pregunta_index is not None:
        # Solo en el cierre de pregunta: revela la correcta recién ahora.
        payload["pregunta_index"] = pregunta_index
        payload["correcta_index"] = sala.preguntas[pregunta_index]["correcta_index"]
    if resultados_guardados is not None:
        # Solo en el ranking final: cuántos intentos reales se cargaron a los estudiantes identificados.
        payload["resultados_guardados"] = resultados_guardados
    return payload


def _pregunta_payload(sala: SalaEnVivo, index: int) -> dict:
    p = sala.preguntas[index]
    return {
        "tipo": "pregunta",
        "index": index,
        "total": len(sala.preguntas),
        "pregunta": p["enunciado"],
        "opciones": p["opciones"],
        "tiempo_limite": sala.tiempo_por_pregunta,
        # SIN "correcta": nunca se le manda al jugador antes de que conteste.
    }


def _jugadores_lista(sala: SalaEnVivo) -> list:
    return [{"apodo": j.apodo, "conectado": j.conectado} for j in sala.jugadores]


def _estado_payload(sala: SalaEnVivo, jugador: Optional[JugadorConectado] = None, para_host: bool = False) -> dict:
    """Foto del estado para (re)sincronizar a quien se une o reconecta. `pregunta`
    solo viene si hay una pregunta todavía abierta; incluye `tiempo_restante`."""
    pregunta = None
    if sala.estado == "jugando" and not sala.ranking_cerrado_actual:
        pregunta = _pregunta_payload(sala, sala.pregunta_actual_index)
        restante = sala.tiempo_por_pregunta - (time.monotonic() - sala.pregunta_inicio)
        pregunta["tiempo_restante"] = max(0, round(restante, 1))
        if jugador is not None:
            pregunta["ya_respondio"] = jugador.respondio_actual
    payload = {
        "tipo": "estado",
        "estado": _ESTADO_PUBLICO.get(sala.estado, sala.estado),
        "pregunta": pregunta,
        "ranking": _ranking_lista(sala),
    }
    if para_host:
        payload["jugadores"] = _jugadores_lista(sala)
    return payload



async def _cerrar_pregunta(sala: SalaEnVivo, host_ws: Optional[WebSocket] = None) -> bool:
    """ÚNICO camino que emite el ranking de cierre de pregunta (con la correcta):
    todos respondieron, venció el tiempo, o el host forzó el avance. Idempotente por
    pregunta (`ranking_cerrado_actual`). `host_ws` solo si quien llama es la tarea del
    host (envío directo, conserva el orden); si no, se encola al host."""
    if sala.estado != "jugando" or sala.ranking_cerrado_actual:
        return False
    sala.ranking_cerrado_actual = True  # sin awaits antes: evita doble emisión
    _cancelar_tarea(sala.timer_task)
    sala.timer_task = None
    payload = _ranking_payload(sala, pregunta_index=sala.pregunta_actual_index)
    _broadcast_jugadores(sala, payload)
    if host_ws is not None:
        await _enviar_host_directo(host_ws, payload)
    else:
        _notificar_host(sala, payload)
    return True


async def _cerrar_si_todos_respondieron(sala: SalaEnVivo) -> None:
    conectados = [j for j in sala.jugadores if j.conectado]
    if conectados and all(j.respondio_actual for j in conectados):
        await _cerrar_pregunta(sala)


async def _vencimiento_pregunta(sala: SalaEnVivo, index: int, segundos: float) -> None:
    try:
        await asyncio.sleep(segundos)
    except asyncio.CancelledError:
        return
    if sala.pregunta_actual_index == index:
        await _cerrar_pregunta(sala)



def _guardar_intento_juego(db: Session, pin: str, sala: SalaEnVivo, jugador: JugadorConectado, total: int) -> None:
    """Carga automática del resultado de un jugador identificado por el MISMO pipeline que usa
    la carga masiva de Excel (puntos, racha, insignias, analítica). Idempotente por PIN+estudiante."""
    puntaje = round(100 * jugador.aciertos / total)
    por_pregunta = {r["pregunta_index"]: r for r in jugador.respuestas}
    errores: list[str] = []
    for index in range(total):
        respuesta = por_pregunta.get(index)
        if respuesta is None or not respuesta["correcta"]:
            pregunta = sala.preguntas[index]
            etiqueta = pregunta.get("tema") or pregunta["enunciado"][:60]
            if etiqueta not in errores:
                errores.append(etiqueta)
    tiempos = [r["tiempo_ms"] for r in jugador.respuestas if r["tiempo_ms"] is not None]
    tema = sala.materia or sala.titulo or "Juego en vivo"
    intento = StudentAttemptRequest(
        student_id=jugador.student_id,
        puntaje=puntaje,
        tiempo_respuesta=round(sum(tiempos) / len(tiempos) / 1000, 2) if tiempos else None,
        errores=errores or None,
        tema=tema,
        materia=tema,
        external_event_id=f"juego:{pin}:{jugador.student_id}",
    )
    _procesar_intento_con_idempotencia(intento, db, origen="juego_en_vivo")


def _guardar_intento_juego_aislado(pin: str, sala: SalaEnVivo, jugador: JugadorConectado, total: int) -> None:
    """Ejecuta `_guardar_intento_juego` en una sesión de BD aislada para poder correr en un worker thread
    sin bloquear el event loop de asyncio (por ejemplo, si el feedback llama a un proveedor LLM)."""
    proveedor = app.dependency_overrides.get(get_db, get_db)
    generador = proveedor()
    db_local = next(generador)
    try:
        _guardar_intento_juego(db_local, pin, sala, jugador, total)
    except Exception:
        db_local.rollback()
        raise
    finally:
        try:
            next(generador)
        except StopIteration:
            pass
        except Exception:
            db_local.close()


async def _terminar_partida(
    db: Session, pin: str, sesion: GameSession, sala: SalaEnVivo, host_ws: Optional[WebSocket]
) -> None:
    """Persiste la participación y las respuestas de TODOS los jugadores (conectados o no,
    identificados o invitados), carga un intento real por cada estudiante identificado,
    marca la sala como terminada y avisa a todos los conectados. Llamar desde la tarea del
    host (con `host_ws`) o desde la gracia por host caído (`host_ws=None`). Idempotente."""
    if sala.estado == "terminado":
        return
    sala.estado = "terminado"  # primero: corta respuestas y cierres concurrentes
    _cancelar_tarea(sala.timer_task)
    _cancelar_tarea(sala.gracia_task)
    sala.timer_task = sala.gracia_task = None

    total = sala.preguntas_lanzadas
    jugadores = list(sala.jugadores)
    for jugador in jugadores:
        posicion = 1 + sum(1 for otro in jugadores if otro.puntaje_acumulado > jugador.puntaje_acumulado)
        participacion = ParticipacionJuego(
            pin=pin, student_id=jugador.student_id, apodo=jugador.apodo, es_invitado=jugador.es_invitado,
            puntaje=jugador.puntaje_acumulado, aciertos=jugador.aciertos, total_preguntas=total,
            posicion=posicion, unido_en=jugador.unido_en,
        )
        db.add(participacion)
        db.flush()
        for r in jugador.respuestas:
            db.add(RespuestaJuego(
                participacion_id=participacion.id, pregunta_index=r["pregunta_index"],
                opcion_index=r["opcion_index"], correcta=r["correcta"], tiempo_respuesta_ms=r["tiempo_ms"],
            ))
    db.commit()  # el historial queda guardado aunque falle la carga de algún intento

    resultados_guardados = 0
    if total > 0:
        for jugador in jugadores:
            if jugador.es_invitado:
                continue  # invitados: sin intentos
            try:
                await asyncio.to_thread(_guardar_intento_juego_aislado, pin, sala, jugador, total)
                resultados_guardados += 1
            except Exception:
                logger.exception("No se pudo guardar el intento de %s en la partida %s", jugador.student_id, pin)

    db.expire_all()
    sesion = db.query(GameSession).filter(GameSession.id == pin).first() or sesion
    sesion.estado = "terminado"
    sesion.terminado_en = datetime.utcnow()
    db.commit()

    payload = _ranking_payload(sala, terminada=True, resultados_guardados=resultados_guardados)
    _broadcast_jugadores(sala, payload)
    for jugador in jugadores:
        # Pide a cada conexión de jugador que se cierre sola, DESPUÉS de haber
        # despachado el ranking final (la cola respeta el orden de llegada).
        if jugador.conectado:
            _encolar(jugador.loop, jugador.cola, _CERRAR_CONEXION)
    if host_ws is not None:
        await _enviar_host_directo(host_ws, payload)
    else:
        _notificar_host(sala, payload)
        if sala.host_cola is not None and sala.host_loop is not None:
            _encolar(sala.host_loop, sala.host_cola, _CERRAR_CONEXION)

    _juegos_en_memoria.pop(pin, None)


async def _manejar_siguiente_pregunta(
    db: Session, pin: str, sesion: GameSession, sala: SalaEnVivo, host_ws: WebSocket
) -> bool:
    """Devuelve True si la partida terminó (no quedan más preguntas)."""
    # Cierra la pregunta actual — solo si todavía no se cerró sola (todos
    # respondieron o venció el tiempo ya mandó este mismo ranking).
    await _cerrar_pregunta(sala, host_ws)

    if sesion.estado == "lobby":
        sesion.estado = "jugando"
        sesion.iniciado_en = datetime.utcnow()
        sala.estado = "jugando"
        siguiente_index = 0
    else:
        siguiente_index = sesion.pregunta_actual_index + 1

    if siguiente_index >= len(sala.preguntas):
        await _terminar_partida(db, pin, sesion, sala, host_ws)
        return True

    sesion.pregunta_actual_index = siguiente_index
    sala.pregunta_actual_index = siguiente_index
    sala.preguntas_lanzadas = siguiente_index + 1
    db.commit()

    for jugador in sala.jugadores:
        jugador.respondio_actual = False
    sala.ranking_cerrado_actual = False
    sala.pregunta_inicio = time.monotonic()
    _cancelar_tarea(sala.timer_task)
    sala.timer_task = asyncio.ensure_future(
        _vencimiento_pregunta(sala, siguiente_index, sala.tiempo_por_pregunta)
    )

    payload = _pregunta_payload(sala, siguiente_index)
    _broadcast_jugadores(sala, payload)
    # Called from the host's own task (reacting to its command), so a direct send is safe.
    await _enviar_host_directo(host_ws, payload)
    return False


async def _manejar_respuesta(sala: SalaEnVivo, jugador: JugadorConectado, opcion_index) -> None:
    """Llamar desde la propia tarea de `jugador` (su `manejar_mensaje`).

    Usa `sala.estado`/`sala.pregunta_actual_index` (no un `GameSession` leído
    por la sesión de BD propia de esta conexión al unirse): ese objeto queda
    desactualizado en cuanto el host avanza la partida, porque cada conexión
    de jugador usa su propia sesión corta e independiente de la del host.

    Se ignoran respuestas duplicadas y las que llegan con la pregunta ya cerrada.
    La respuesta se guarda en el jugador y se persiste al terminar la partida."""
    if sala.estado != "jugando" or sala.ranking_cerrado_actual or jugador.respondio_actual:
        return

    pregunta = sala.preguntas[sala.pregunta_actual_index]
    valida = type(opcion_index) is int and 0 <= opcion_index < len(pregunta["opciones"])
    correcta = valida and opcion_index == pregunta["correcta_index"]
    if correcta:
        jugador.aciertos += 1
        jugador.puntaje_acumulado += 100  # 100 puntos fijos por correcta, sin bonus por velocidad
    transcurrido = min(max(time.monotonic() - sala.pregunta_inicio, 0.0), float(sala.tiempo_por_pregunta))
    jugador.respuestas.append({
        "pregunta_index": sala.pregunta_actual_index,
        "opcion_index": opcion_index if valida else None,
        "correcta": correcta,
        "tiempo_ms": int(transcurrido * 1000),
    })
    jugador.respondio_actual = True

    _notificar_host(sala, {"tipo": "jugador_respondio", "apodo": jugador.apodo})
    await _cerrar_si_todos_respondieron(sala)


@app.post("/juegos", response_model=CrearJuegoResponse)
def crear_juego(
    request: CrearJuegoRequest,
    user: AccountUser = Depends(require_docente),
    db: Session = Depends(get_db),
):
    """Docente/admin crea una sala a partir de un cuestionario (propio, de ejemplo, o cualquiera si
    es admin). Las preguntas se copian a la partida en este momento."""
    _purgar_salas_abandonadas()
    cuestionario = _cuestionario_o_error(db, request.cuestionario_id, user, editar=False)
    if request.curso_id is not None:
        curso = _curso_o_error(db, request.curso_id, user)
        if not curso.activo:
            raise HTTPException(status_code=409, detail="El curso está archivado")
    snapshot = cuestionarios.snapshot_preguntas(cuestionario)
    pin = _generar_pin_unico(db)
    sesion = GameSession(
        id=pin, creado_por=user.username, docente_id=user.id, estado="lobby", pregunta_actual_index=0,
        cuestionario_id=cuestionario.id, titulo=cuestionario.titulo, materia=cuestionario.materia,
        preguntas_json=json.dumps(snapshot, ensure_ascii=False),
        tiempo_por_pregunta=request.tiempo_por_pregunta, permitir_invitados=request.permitir_invitados,
        curso_id=request.curso_id,
    )
    db.add(sesion)
    db.commit()
    _juegos_en_memoria[pin] = SalaEnVivo(
        snapshot, request.tiempo_por_pregunta, request.permitir_invitados,
        cuestionario.titulo, cuestionario.materia,
    )
    return CrearJuegoResponse(pin=pin, link=f"/juego/{pin}")


@app.get(
    "/juegos/{pin}",
    response_model=JuegoEstadoResponse,
    dependencies=[Depends(_rate_limit("juegos_estado", 60, 60))],
)
def estado_juego(pin: str, db: Session = Depends(get_db)):
    """Pública (sin auth): la usa la pantalla de 'unirse' antes de loguearse al WS.
    PIN inexistente no es un 404: es una consulta de disponibilidad normal."""
    _purgar_salas_abandonadas()
    sesion = db.query(GameSession).filter(GameSession.id == pin).first()
    if not sesion:
        return JuegoEstadoResponse(existe=False, estado=None, jugadores_conectados=0)
    sala = _juegos_en_memoria.get(pin)
    conectados = len([j for j in sala.jugadores if j.conectado]) if sala else 0
    curso = db.query(Curso).filter(Curso.id == sesion.curso_id).first() if sesion.curso_id else None
    return JuegoEstadoResponse(
        existe=True, estado=sesion.estado, jugadores_conectados=conectados,
        titulo=sesion.titulo, permitir_invitados=bool(sesion.permitir_invitados),
        curso_nombre=curso.nombre if curso else None,
    )



async def _gracia_host(pin: str, sala: SalaEnVivo) -> None:
    """Si el host no vuelve dentro de `HOST_GRACIA_SEGUNDOS`, termina la partida
    (persiste resultados y manda el ranking final igual que una terminación normal)."""
    try:
        await asyncio.sleep(HOST_GRACIA_SEGUNDOS)
    except asyncio.CancelledError:
        return
    if sala.host_ws is not None or sala.estado == "terminado":
        return
    db = _abrir_sesion_db()
    try:
        sesion = db.query(GameSession).filter(GameSession.id == pin).first()
        if sesion and sesion.estado != "terminado":
            await _terminar_partida(db, pin, sesion, sala, None)
    finally:
        db.close()



@app.websocket("/ws/juegos/{pin}/host")
async def ws_juego_host(websocket: WebSocket, pin: str, token: Optional[str] = Query(None)):
    """Auth del docente/admin vía token de sesión normal por query string (el patrón
    estándar para WS, ya que el navegador no manda headers custom fácilmente acá).
    Los rechazos mandan `{"tipo":"error"}` y cierran con 1008.

    No usa `Depends(get_db)`: una sesión de BD inyectada así quedaría abierta
    durante TODA la conexión (mientras se espera el próximo mensaje del host,
    que puede tardar minutos), bloqueando a otras sesiones/conexiones que
    necesiten la misma BD mientras tanto. Se abre una sesión nueva y corta
    solo para cada operación puntual, igual que hace `startup_event`.
    """
    db = _abrir_sesion_db()
    try:
        user = auth.validate_session(db, token) if token else None
        if not user or user.role not in ("docente", "admin"):
            await _rechazar_ws(websocket, "No autorizado")
            return

        sesion = db.query(GameSession).filter(GameSession.id == pin).first()
        if not sesion or not sesion.preguntas_json or (user.role != "admin" and sesion.creado_por != user.username):
            # Sala inexistente, o de otro docente: no debería poder controlarla (admin sí puede).
            await _rechazar_ws(websocket, "La partida no existe")
            return
        if sesion.estado == "terminado":
            await _rechazar_ws(websocket, "La partida ya terminó")
            return
        estado_db, index_db = sesion.estado, sesion.pregunta_actual_index
        sala = _obtener_sala(pin, sesion)
        sala.ultima_actividad = time.monotonic()
    finally:
        db.close()

    await websocket.accept()
    if sala.estado == "lobby" and estado_db == "jugando":
        # Sala recreada tras perder memoria (reinicio): retoma desde la BD, sin pregunta abierta.
        sala.estado, sala.pregunta_actual_index, sala.ranking_cerrado_actual = "jugando", index_db, True
        sala.preguntas_lanzadas = index_db + 1

    # Reconexión: cancela la gracia y desplaza una conexión de host anterior, si la hay.
    _cancelar_tarea(sala.gracia_task)
    sala.gracia_task = None
    if sala.host_cola is not None and sala.host_loop is not None:
        _encolar(sala.host_loop, sala.host_cola, _CERRAR_CONEXION)
    sala.host_ws = websocket
    sala.host_cola = asyncio.Queue()
    sala.host_loop = asyncio.get_event_loop()
    # Encolado ANTES de cualquier otro mensaje: lo primero que ve el host es el estado.
    sala.host_cola.put_nowait(_estado_payload(sala, para_host=True))

    async def manejar_mensaje_host(data: object) -> bool:
        tipo = data.get("tipo") if isinstance(data, dict) else None
        if tipo not in ("siguiente_pregunta", "terminar"):
            return True
        db = _abrir_sesion_db()
        try:
            sesion_actual = db.query(GameSession).filter(GameSession.id == pin).first()
            if sala.estado == "terminado" or sesion_actual is None:
                return False
            if tipo == "siguiente_pregunta":
                terminado = await _manejar_siguiente_pregunta(db, pin, sesion_actual, sala, websocket)
            else:
                await _terminar_partida(db, pin, sesion_actual, sala, websocket)
                terminado = True
        finally:
            db.close()
        return not terminado

    try:
        await _bucle_conexion(websocket, sala.host_cola, manejar_mensaje_host)
    finally:
        if sala.host_ws is websocket:
            sala.host_ws = None
            sala.host_cola = None
            sala.host_loop = None
            if sala.estado != "terminado":
                _cancelar_tarea(sala.gracia_task)
                sala.gracia_task = asyncio.ensure_future(_gracia_host(pin, sala))



@app.websocket("/ws/juegos/{pin}/jugador")
async def ws_juego_jugador(websocket: WebSocket, pin: str):
    """Misma razón que en el host para no usar `Depends(get_db)`: la BD solo
    hace falta un instante al unirse, no durante toda la espera de preguntas.

    Primer mensaje: `{apodo, token?, jugador_token?}`. `token` = sesión de estudiante (jugador
    identificado, ligado a su cuenta); sin `token` solo entran invitados si la partida lo permite."""
    db = _abrir_sesion_db()
    try:
        sesion = db.query(GameSession).filter(GameSession.id == pin).first()
        if not sesion or not sesion.preguntas_json:
            await _rechazar_ws(websocket, "La partida no existe")
            return
        if sesion.estado == "terminado":
            await _rechazar_ws(websocket, "La partida ya terminó")
            return
        sala = _obtener_sala(pin, sesion)

        await websocket.accept()

        try:
            primer_mensaje = await websocket.receive_json()
        except WebSocketDisconnect:
            return
        except (ValueError, KeyError):
            await websocket.send_json({
                "tipo": "error",
                "mensaje": "Formato de mensaje inválido (se esperaba JSON)",
            })
            await websocket.close(code=1008)
            return
        sala.ultima_actividad = time.monotonic()

        if not isinstance(primer_mensaje, dict):
            primer_mensaje = {}

        # Reconexión: un `jugador_token` válido de ESTA sala reengancha el mismo slot
        # (puntaje y estado de respuesta intactos) sin revalidar apodo ni sesión.
        token_reconexion = primer_mensaje.get("jugador_token")
        jugador_previo = None
        if isinstance(token_reconexion, str) and token_reconexion:
            jugador_previo = next(
                (j for j in sala.jugadores if secrets.compare_digest(j.token, token_reconexion)), None
            )

        apodo = str(primer_mensaje.get("apodo") or "").strip()
        student_id_valido = None
        if jugador_previo is None:
            token_sesion = primer_mensaje.get("token")
            error = None
            if token_sesion:
                user = auth.validate_session(db, token_sesion) if isinstance(token_sesion, str) else None
                if not user or user.role != "estudiante":
                    # Una sesión inválida NUNCA entra como invitado silenciosamente.
                    error = "Tu sesión no es válida. Inicia sesión como estudiante e inténtalo de nuevo"
                elif user.debe_cambiar_password:
                    error = MENSAJE_CAMBIAR_PASSWORD
                elif sesion.curso_id and not cursos_svc.esta_matriculado(
                    db, sesion.curso_id, auth.student_id_de_usuario(user.username)
                ):
                    error = "No estás matriculado en este curso"
                else:
                    student_id_valido = auth.student_id_de_usuario(user.username)
                    if not apodo:
                        perfil = db.query(StudentProfile).filter(
                            StudentProfile.student_id == student_id_valido
                        ).first()
                        apodo = ((perfil.nombre if perfil and perfil.nombre else user.username) or "").strip()[:20]
            elif not sala.permitir_invitados:
                error = "Esta partida requiere iniciar sesión"
            if error is None:
                error = _validar_apodo(db, apodo)
            if error:
                await websocket.send_json({"tipo": "error", "mensaje": error})
                await websocket.close(code=1008)
                return
    finally:
        db.close()

    # Desde acá NO hay awaits hasta el final del bloque: el chequeo de apodo/cuenta duplicados,
    # el alta y el snapshot de estado son atómicos respecto de otras conexiones.
    if sala.estado == "terminado":
        await websocket.send_json({"tipo": "error", "mensaje": "La partida ya terminó"})
        await websocket.close(code=1008)
        return

    if jugador_previo is None and student_id_valido:
        # Una sola conexión por estudiante y partida.
        existente = next((j for j in sala.jugadores if j.student_id == student_id_valido), None)
        if existente is not None:
            if existente.conectado:
                await websocket.send_json({
                    "tipo": "error",
                    "mensaje": "Ya estás conectado a esta partida desde otro dispositivo o pestaña",
                })
                await websocket.close(code=1008)
                return
            jugador_previo = existente  # volvió tras desconectarse: recupera su lugar y su puntaje

    if jugador_previo is not None and jugador_previo in sala.jugadores:
        jugador = jugador_previo
        if jugador.conectado:
            _encolar(jugador.loop, jugador.cola, _CERRAR_CONEXION)  # desplaza la conexión vieja
        jugador.websocket = websocket
        jugador.cola = asyncio.Queue()
        jugador.loop = asyncio.get_event_loop()
        jugador.conectado = True
        nuevo = False
    else:
        apodo_norm = apodo.casefold()
        if not apodo or any(j.apodo.strip().casefold() == apodo_norm for j in sala.jugadores):
            mensaje = "Ese apodo ya está en uso en esta partida" if apodo else "El apodo no puede estar vacío"
            await websocket.send_json({"tipo": "error", "mensaje": mensaje})
            await websocket.close(code=1008)
            return
        jugador = JugadorConectado(websocket, apodo, student_id_valido)
        sala.jugadores.append(jugador)
        nuevo = True

    # Primero bienvenida + estado (quedan antes de cualquier broadcast posterior).
    jugador.cola.put_nowait({"tipo": "bienvenida", "jugador_token": jugador.token, "apodo": jugador.apodo})
    jugador.cola.put_nowait(_estado_payload(sala, jugador))
    if nuevo:
        _notificar_host(sala, {"tipo": "jugador_unido", "apodo": jugador.apodo})
    _notificar_host(sala, {"tipo": "jugadores", "jugadores": _jugadores_lista(sala)})

    async def manejar_mensaje_jugador(data: object) -> bool:
        if isinstance(data, dict) and data.get("tipo") == "responder":
            await _manejar_respuesta(sala, jugador, data.get("opcion_index"))
        return True

    try:
        await _bucle_conexion(websocket, jugador.cola, manejar_mensaje_jugador)
    finally:
        # Si esta conexión fue desplazada por una reconexión, el jugador ya no es "suyo".
        if jugador.websocket is websocket:
            jugador.conectado = False
            if sala.estado != "terminado":
                _notificar_host(sala, {"tipo": "jugador_salio", "apodo": jugador.apodo})
                _notificar_host(sala, {"tipo": "jugadores", "jugadores": _jugadores_lista(sala)})
                # Los que quedan conectados pueden ser todos los que faltaban por responder.
                await _cerrar_si_todos_respondieron(sala)



# ============ HISTORIAL DE PARTIDAS (docente/admin) ============

def _juego_visible(db: Session, user: AccountUser, pin: str) -> GameSession:
    """Partida del docente (el admin ve todas). Ajena o inexistente: 404, sin revelar cuál."""
    sesion = db.query(GameSession).filter(GameSession.id == pin, GameSession.preguntas_json.isnot(None)).first()
    if not sesion or (user.role != "admin" and sesion.creado_por != user.username):
        raise HTTPException(status_code=404, detail="La partida no existe")
    return sesion


def _pct_aciertos(participaciones: list) -> Optional[float]:
    valores = [100 * p.aciertos / p.total_preguntas for p in participaciones if p.total_preguntas]
    return round(sum(valores) / len(valores), 1) if valores else None


def _cursos_resumen(db: Session, ids: set) -> dict:
    if not ids:
        return {}
    return {c.id: cursos_svc.resumen(c) for c in db.query(Curso).filter(Curso.id.in_(ids)).all()}


@app.get("/docente/juegos")
def listar_juegos(
    curso_id: Optional[int] = Query(None, description="Solo las partidas de este curso"),
    user: AccountUser = Depends(require_docente), db: Session = Depends(get_db),
):
    """Historial de partidas (más nuevas primero). `participantes` incluye a los invitados; `curso` es
    {id, nombre, paralelo} o null si la partida no es de un curso."""
    _purgar_salas_abandonadas()
    q = db.query(GameSession).filter(GameSession.preguntas_json.isnot(None))
    if user.role != "admin":
        q = q.filter(GameSession.creado_por == user.username)
    if curso_id is not None:
        q = q.filter(GameSession.curso_id == curso_id)
    juegos = q.order_by(GameSession.creado_en.desc()).all()
    cursos_por_id = _cursos_resumen(db, {j.curso_id for j in juegos if j.curso_id})
    por_pin: dict[str, list] = {}
    if juegos:
        for p in db.query(ParticipacionJuego).filter(ParticipacionJuego.pin.in_([j.id for j in juegos])).all():
            por_pin.setdefault(p.pin, []).append(p)
    return [
        {
            "pin": j.id,
            "titulo": j.titulo,
            "creado_en": j.creado_en.isoformat() if j.creado_en else None,
            "terminado_en": j.terminado_en.isoformat() if j.terminado_en else None,
            "estado": _ESTADO_PUBLICO.get(j.estado, j.estado),
            "participantes": len(por_pin.get(j.id, [])),
            "invitados": sum(1 for p in por_pin.get(j.id, []) if p.es_invitado),
            "promedio_aciertos_pct": _pct_aciertos(por_pin.get(j.id, [])),
            "curso": cursos_por_id.get(j.curso_id),
        }
        for j in juegos
    ]


def _detalle_juego(db: Session, user: AccountUser, pin: str) -> dict:
    sesion = _juego_visible(db, user, pin)
    preguntas = json.loads(sesion.preguntas_json or "[]")
    participaciones = db.query(ParticipacionJuego).filter(ParticipacionJuego.pin == pin).order_by(
        ParticipacionJuego.posicion, ParticipacionJuego.id
    ).all()
    ids = [p.student_id for p in participaciones if p.student_id]
    nombres = {
        s.student_id: s.nombre
        for s in db.query(StudentProfile).filter(StudentProfile.student_id.in_(ids)).all()
    } if ids else {}

    distribucion = [[0] * len(p["opciones"]) for p in preguntas]
    correctas = [0] * len(preguntas)
    respuestas = db.query(RespuestaJuego).join(
        ParticipacionJuego, RespuestaJuego.participacion_id == ParticipacionJuego.id
    ).filter(ParticipacionJuego.pin == pin).all()
    for r in respuestas:
        if 0 <= r.pregunta_index < len(preguntas):
            if r.opcion_index is not None and 0 <= r.opcion_index < len(distribucion[r.pregunta_index]):
                distribucion[r.pregunta_index][r.opcion_index] += 1
            if r.correcta:
                correctas[r.pregunta_index] += 1

    analisis_pedagogico = StudentAnalytics.analizar_partida_pedagogica(
        preguntas, respuestas, participaciones
    )
    extra_por_pregunta = {item["index"]: item for item in analisis_pedagogico["por_pregunta"]}

    lanzadas = max((p.total_preguntas or 0 for p in participaciones), default=0)
    return {
        "juego": {
            "pin": sesion.id,
            "titulo": sesion.titulo,
            "cuestionario_id": sesion.cuestionario_id,
            "docente": sesion.creado_por,
            "curso": _cursos_resumen(db, {sesion.curso_id}).get(sesion.curso_id) if sesion.curso_id else None,
            "estado": _ESTADO_PUBLICO.get(sesion.estado, sesion.estado),
            "tiempo_por_pregunta": sesion.tiempo_por_pregunta,
            "permitir_invitados": bool(sesion.permitir_invitados),
            "total_preguntas": len(preguntas),
            "participantes": len(participaciones),
            "invitados": sum(1 for p in participaciones if p.es_invitado),
            "promedio_aciertos_pct": _pct_aciertos(participaciones),
            "creado_en": sesion.creado_en.isoformat() if sesion.creado_en else None,
            "iniciado_en": sesion.iniciado_en.isoformat() if sesion.iniciado_en else None,
            "terminado_en": sesion.terminado_en.isoformat() if sesion.terminado_en else None,
        },
        "ranking": [
            {
                "posicion": p.posicion,
                "apodo": p.apodo,
                "nombre": nombres.get(p.student_id) if p.student_id else None,
                "usuario": auth.usuario_de_student_id(p.student_id) if p.student_id else None,
                "es_invitado": bool(p.es_invitado),
                "puntaje": p.puntaje,
                "aciertos": p.aciertos,
                "total": p.total_preguntas,
            }
            for p in participaciones
        ],
        "preguntas": [
            {
                "index": i,
                "enunciado": q["enunciado"],
                "tema": extra_por_pregunta.get(i, {}).get("tema", q.get("tema") or "General"),
                "opciones": q["opciones"],
                "correcta_index": q["correcta_index"],
                "distribucion": distribucion[i],
                # % sobre los participantes; None si la pregunta nunca se llegó a abrir.
                "pct_aciertos": (
                    round(100 * correctas[i] / len(participaciones), 1)
                    if participaciones and i < lanzadas else None
                ),
                "tiempo_promedio_s": extra_por_pregunta.get(i, {}).get("tiempo_promedio_s"),
                "sin_responder": extra_por_pregunta.get(i, {}).get("sin_responder", 0),
                "distractor_dominante": extra_por_pregunta.get(i, {}).get("distractor_dominante"),
            }
            for i, q in enumerate(preguntas)
        ],
        "analisis_pedagogico": {
            "resumen_temas": analisis_pedagogico["resumen_temas"],
            "recomendaciones_clase": analisis_pedagogico["recomendaciones_clase"],
            "preguntas_criticas": analisis_pedagogico["preguntas_criticas"],
        },
    }


@app.get("/docente/juegos/{pin}")
def detalle_juego(pin: str, user: AccountUser = Depends(require_docente), db: Session = Depends(get_db)):
    """Meta de la partida + ranking final + estadística por pregunta (desde el snapshot)."""
    return _detalle_juego(db, user, pin)


def _escribir_fila(hoja, valores: list) -> None:
    """Agrega una fila; el texto que empieza con = + - @ se fuerza a texto (no se evalúa como
    fórmula al abrir el .xlsx: los apodos los escriben los jugadores)."""
    hoja.append(valores)
    for celda in hoja[hoja.max_row]:
        if isinstance(celda.value, str) and celda.data_type == "f":
            celda.data_type = "s"


@app.get("/docente/juegos/{pin}/exportar")
def exportar_juego(pin: str, user: AccountUser = Depends(require_docente), db: Session = Depends(get_db)):
    """Descarga el resultado de la partida en .xlsx (hojas Ranking y Preguntas)."""
    import openpyxl

    detalle = _detalle_juego(db, user, pin)
    libro = openpyxl.Workbook()
    ranking = libro.active
    ranking.title = "Ranking"
    _escribir_fila(ranking, ["Posición", "Apodo", "Nombre", "Usuario", "Invitado", "Puntaje", "Aciertos", "Total preguntas"])
    for r in detalle["ranking"]:
        _escribir_fila(ranking, [
            r["posicion"], r["apodo"], r["nombre"], r["usuario"],
            "Sí" if r["es_invitado"] else "No", r["puntaje"], r["aciertos"], r["total"],
        ])
    preguntas = libro.create_sheet("Preguntas")
    _escribir_fila(preguntas, [
        "N.º", "Pregunta", "Opción A", "Opción B", "Opción C", "Opción D", "Correcta",
        "Resp. A", "Resp. B", "Resp. C", "Resp. D", "% aciertos",
    ])
    for q in detalle["preguntas"]:
        opciones = q["opciones"] + [None] * (4 - len(q["opciones"]))
        distribucion = q["distribucion"] + [None] * (4 - len(q["distribucion"]))
        _escribir_fila(preguntas, [
            q["index"] + 1, q["enunciado"], *opciones, "ABCD"[q["correcta_index"]], *distribucion, q["pct_aciertos"],
        ])
    buffer = io.BytesIO()
    libro.save(buffer)
    return Response(
        content=buffer.getvalue(),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="partida-{pin}.xlsx"'},
    )



# ============ ADMIN: PALABRAS PROHIBIDAS EN APODOS (JUEGO EN VIVO) ============

@app.get(
    "/admin/palabras-prohibidas",
    response_model=list[BannedNicknameResponse],
    dependencies=[Depends(require_admin)],
)
def listar_palabras_prohibidas(db: Session = Depends(get_db)):
    """Admin lista todas las palabras prohibidas en apodos."""
    return db.query(BannedNickname).all()


@app.post(
    "/admin/palabras-prohibidas",
    response_model=BannedNicknameResponse,
)
def crear_palabra_prohibida(
    request: BannedNicknameRequest,
    admin: AccountUser = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Admin agrega una palabra prohibida. Se normaliza a minúscula; duplicados dan 409."""
    palabra = request.palabra.strip().lower()
    if not palabra:
        raise HTTPException(status_code=400, detail="palabra no puede estar vacía")
    if db.query(BannedNickname).filter(BannedNickname.palabra == palabra).first():
        raise HTTPException(status_code=409, detail="La palabra ya está prohibida")

    fila = BannedNickname(palabra=palabra, creado_por=admin.username)
    db.add(fila)
    db.commit()
    db.refresh(fila)
    return fila


@app.delete(
    "/admin/palabras-prohibidas/{palabra_id}",
    dependencies=[Depends(require_admin)],
)
def borrar_palabra_prohibida(palabra_id: int, db: Session = Depends(get_db)):
    """Admin borra una palabra prohibida."""
    fila = db.query(BannedNickname).filter(BannedNickname.id == palabra_id).first()
    if not fila:
        raise HTTPException(status_code=404, detail="Palabra no encontrada")
    db.delete(fila)
    db.commit()
    return {"detail": "palabra eliminada"}



# ============ CHAT CON EL AGENTE ============

@app.post(
    "/chatbot/mensaje",
    response_model=ChatMessageResponse,
    dependencies=[Depends(_rate_limit("chatbot_mensaje", 30, 60))],
)
def chatbot_mensaje(
    request: ChatMessageRequest,
    user: AccountUser = Depends(require_estudiante),
    db: Session = Depends(get_db),
):
    """Conversación con memoria interna del estudiante de la sesión."""
    estudiante = _perfil_estudiante(db, user)
    student_id = estudiante.student_id

    db.add(AgentMessage(
        student_id=student_id,
        rol="user",
        mensaje=request.mensaje,
        fecha=datetime.utcnow()
    ))
    db.commit()

    historial_db = db.query(AgentMessage).filter(
        AgentMessage.student_id == student_id
    ).order_by(AgentMessage.fecha.desc(), AgentMessage.id.desc()).limit(8).all()

    historial = [
        {"rol": item.rol, "mensaje": item.mensaje}
        for item in reversed(historial_db)
    ]

    total_intentos = db.query(AttemptHistory).filter(
        AttemptHistory.student_id == student_id
    ).count()

    intentos_recientes = db.query(AttemptHistory).filter(
        AttemptHistory.student_id == student_id
    ).order_by(AttemptHistory.fecha.desc(), AttemptHistory.id.desc()).limit(3).all()

    analisis_tendencia = StudentAnalytics.analizar_tendencia(db, student_id)
    patrones = StudentAnalytics.detectar_patrones_error(db, student_id)
    promedio = StudentAnalytics.calcular_promedio_desempeno(db, student_id)
    diagnostico = StudentAnalytics.diagnosticar_estudiante(db, student_id)
    errores_frecuentes = patrones["errores_frecuentes"]
    tendencia = analisis_tendencia["tendencia"]

    contexto_parts = []
    if estudiante.nombre:
        contexto_parts.append(f"Nombre: {estudiante.nombre}")
    contexto_parts.append(f"Nivel: {estudiante.nivel_actual}")
    contexto_parts.append(f"Puntos totales: {estudiante.puntos_totales}")
    contexto_parts.append(f"Racha: {estudiante.racha_dias}")
    if total_intentos > 0:
        contexto_parts.append(f"Intentos: {total_intentos}")
        contexto_parts.append(f"Promedio: {promedio}")
        contexto_parts.append(f"Tendencia: {tendencia}")
        contexto_parts.append(
            "Ultimos puntajes: " + ", ".join(str(int(x.puntaje)) for x in intentos_recientes)
        )
    if errores_frecuentes:
        contexto_parts.append("Errores frecuentes: " + ", ".join(errores_frecuentes))
    perfil_vel = diagnostico.get("perfil_velocidad") or {}
    if perfil_vel.get("perfil") and perfil_vel.get("perfil") != "sin_datos":
        contexto_parts.append(f"Ritmo: {perfil_vel['etiqueta']}")
    if diagnostico.get("plan_estudio"):
        contexto_parts.append(f"Prioridad: {diagnostico['plan_estudio'][0]['titulo']}")

    contexto_estudiante = " | ".join(contexto_parts)
    perfil_estudiante = {
        "nombre": estudiante.nombre,
        "nivel_actual": estudiante.nivel_actual,
        "promedio": promedio,
        "tendencia": tendencia,
        "errores_frecuentes": errores_frecuentes,
        "racha_dias": estudiante.racha_dias,
        "puntos_totales": estudiante.puntos_totales,
        "total_intentos": total_intentos,
        "plan_estudio": diagnostico["plan_estudio"],
        "dominio_temas": diagnostico["dominio_temas"],
        "errores_detallados": diagnostico["errores_detallados"],
        "perfil_velocidad": diagnostico["perfil_velocidad"],
        "diagnostico": diagnostico,
    }

    respuesta = get_ai_engine(db).generar_respuesta_chat(
        mensaje_usuario=request.mensaje,
        historial=historial,
        contexto_estudiante=contexto_estudiante,
        perfil_estudiante=perfil_estudiante,
    )

    db.add(AgentMessage(
        student_id=student_id,
        rol="assistant",
        mensaje=respuesta["respuesta"],
        fecha=datetime.utcnow()
    ))
    db.commit()

    return ChatMessageResponse(
        student_id=student_id,
        respuesta=respuesta["respuesta"],
        fuente=respuesta["fuente"],
        historial_usado=len(historial),
        contexto=contexto_estudiante,
    )


def _clave_conversacion_usuario(user: AccountUser) -> str:
    """Clave de memoria en `AgentMessage` para cualquier rol autenticado."""
    if user.role == "estudiante":
        return auth.student_id_de_usuario(user.username)
    return f"staff_{user.id}"


def _resumen_cuestionarios_asistente(db: Session, user: AccountUser) -> dict:
    """Resumen en vivo de cuestionarios visibles para el docente (propios + ejemplos) o admin (todos)."""
    q = db.query(Cuestionario)
    if user.role != "admin":
        q = q.filter((Cuestionario.docente_id == user.id) | (Cuestionario.es_ejemplo.is_(True)))
    lista = q.order_by(
        Cuestionario.es_ejemplo.desc(), Cuestionario.actualizado_en.desc(), Cuestionario.id.desc()
    ).all()
    ejemplos = sum(1 for c in lista if c.es_ejemplo)
    propios = sum(1 for c in lista if not c.es_ejemplo)
    recientes = [
        {
            "id": c.id,
            "titulo": c.titulo,
            "materia": c.materia,
            "total_preguntas": len(c.preguntas or []),
            "es_ejemplo": bool(c.es_ejemplo),
        }
        for c in lista[:5]
    ]
    return {
        "total": len(lista),
        "propios": propios,
        "ejemplos": ejemplos,
        "recientes": recientes,
    }


def _resumen_juegos_asistente(db: Session, user: AccountUser) -> dict:
    """Resumen en vivo de partidas en vivo / historial (propias para docente, todas para admin)."""
    q = db.query(GameSession).filter(GameSession.preguntas_json.isnot(None))
    if user.role != "admin":
        q = q.filter(GameSession.creado_por == user.username)
    juegos = q.order_by(GameSession.creado_en.desc()).all()
    en_curso = sum(1 for j in juegos if j.estado in ("lobby", "jugando"))
    terminados = sum(1 for j in juegos if j.estado == "terminado")
    top = juegos[:5]
    counts: dict[str, int] = {}
    if top:
        pins = [j.id for j in top]
        for pin, total_p in (
            db.query(ParticipacionJuego.pin, func.count(ParticipacionJuego.id))
            .filter(ParticipacionJuego.pin.in_(pins))
            .group_by(ParticipacionJuego.pin)
            .all()
        ):
            counts[pin] = int(total_p or 0)
    recientes = [
        {
            "pin": j.id,
            "titulo": j.titulo or "Partida sin título",
            "estado": _ESTADO_PUBLICO.get(j.estado, j.estado),
            "participantes": counts.get(j.id, 0),
            "fecha": (j.terminado_en or j.creado_en).isoformat() if (j.terminado_en or j.creado_en) else None,
        }
        for j in top
    ]
    return {
        "total": len(juegos),
        "en_curso": en_curso,
        "terminados": terminados,
        "recientes": recientes,
    }


def _resumen_periodos_asistente(db: Session) -> dict:
    """Resumen en vivo de períodos académicos (vigente, activos, cerrados y lista)."""
    periodos = (
        db.query(PeriodoAcademico)
        .order_by(PeriodoAcademico.es_vigente.desc(), PeriodoAcademico.activo.desc(), PeriodoAcademico.id.desc())
        .all()
    )
    vigente = next((p.nombre for p in periodos if p.es_vigente), None)
    activos = sum(1 for p in periodos if p.activo)
    cerrados = len(periodos) - activos
    return {
        "vigente": vigente,
        "activos": activos,
        "cerrados": cerrados,
        "total": len(periodos),
        "lista": [
            {"nombre": p.nombre, "es_vigente": bool(p.es_vigente), "activo": bool(p.activo)}
            for p in periodos[:8]
        ],
    }


def _resumen_cursos_asistente(db: Session, user: AccountUser) -> dict:
    """Resumen en vivo de cursos activos y archivados (del docente o globales para admin)."""
    q = db.query(Curso)
    if user.role != "admin":
        q = q.filter(Curso.docente_id == user.id)
    cursos = q.order_by(Curso.activo.desc(), Curso.id.desc()).all()
    activos = [c for c in cursos if c.activo]
    archivados = len(cursos) - len(activos)
    return {
        "activos": len(activos),
        "archivados": archivados,
        "total": len(cursos),
        "nombres_recientes": [
            f"{c.nombre}{' ' + c.paralelo if c.paralelo else ''}".strip()
            for c in activos[:5]
        ],
    }


def _resumen_integraciones_asistente(db: Session) -> dict:
    """Resumen en vivo de integraciones externas, tokens de servicio activos y moderación (admin)."""
    habilitadas = [
        integraciones.PLATAFORMAS[p]["nombre"]
        for p in integraciones.PLATAFORMAS
        if integraciones.esta_habilitada(db, p)
    ]
    ahora = datetime.utcnow()
    tokens_activos = (
        db.query(IntegrationToken)
        .filter(IntegrationToken.revocado.is_(False), IntegrationToken.expira_en >= ahora)
        .count()
    )
    palabras_prohibidas = db.query(BannedNickname).count()
    return {
        "habilitadas": habilitadas,
        "disponibles": [integraciones.PLATAFORMAS[p]["nombre"] for p in integraciones.PLATAFORMAS],
        "tokens_activos": tokens_activos,
        "palabras_prohibidas": palabras_prohibidas,
    }


def _construir_contexto_estudiante_asistente(
    db: Session,
    user: AccountUser,
    seccion_actual: Optional[str] = None,
) -> tuple[dict, str]:
    estudiante = _perfil_estudiante(db, user)
    student_id = estudiante.student_id
    seccion_norm = normalizar_seccion(seccion_actual, rol="estudiante")

    total_intentos = db.query(AttemptHistory).filter(
        AttemptHistory.student_id == student_id
    ).count()

    intentos_recientes = db.query(AttemptHistory).filter(
        AttemptHistory.student_id == student_id
    ).order_by(AttemptHistory.fecha.desc(), AttemptHistory.id.desc()).limit(3).all()

    cursos_est_rows = (
        db.query(Curso)
        .join(Matricula, Matricula.curso_id == Curso.id)
        .filter(Matricula.student_id == student_id, Curso.activo.is_(True))
        .order_by(Curso.id.desc())
        .all()
    )
    cursos_inscritos = [
        f"{c.nombre}{' ' + c.paralelo if c.paralelo else ''}".strip()
        for c in cursos_est_rows[:6]
    ]

    analisis_tendencia = StudentAnalytics.analizar_tendencia(db, student_id)
    patrones = StudentAnalytics.detectar_patrones_error(db, student_id)
    promedio = StudentAnalytics.calcular_promedio_desempeno(db, student_id)
    diagnostico = StudentAnalytics.diagnosticar_estudiante(db, student_id)
    errores_frecuentes = patrones["errores_frecuentes"]
    tendencia = analisis_tendencia["tendencia"]

    contexto_parts = []
    if estudiante.nombre:
        contexto_parts.append(f"Nombre: {estudiante.nombre}")
    contexto_parts.append(f"Nivel: {estudiante.nivel_actual}")
    contexto_parts.append(f"Puntos totales: {estudiante.puntos_totales}")
    contexto_parts.append(f"Racha: {estudiante.racha_dias}")
    if total_intentos > 0:
        contexto_parts.append(f"Intentos: {total_intentos}")
        contexto_parts.append(f"Promedio: {promedio}")
        contexto_parts.append(f"Tendencia: {tendencia}")
        contexto_parts.append(
            "Ultimos puntajes: " + ", ".join(str(int(x.puntaje)) for x in intentos_recientes)
        )
    if errores_frecuentes:
        contexto_parts.append("Errores frecuentes: " + ", ".join(errores_frecuentes))
    perfil_vel = diagnostico.get("perfil_velocidad") or {}
    if perfil_vel.get("perfil") and perfil_vel.get("perfil") != "sin_datos":
        contexto_parts.append(f"Ritmo: {perfil_vel['etiqueta']}")
    if diagnostico.get("plan_estudio"):
        contexto_parts.append(f"Prioridad: {diagnostico['plan_estudio'][0]['titulo']}")
    if seccion_actual:
        contexto_parts.append(f"Sección: {seccion_norm}")

    contexto_texto = " | ".join(contexto_parts)
    perfil_estudiante = {
        "nombre": estudiante.nombre,
        "nivel_actual": estudiante.nivel_actual,
        "promedio": promedio,
        "tendencia": tendencia,
        "errores_frecuentes": errores_frecuentes,
        "racha_dias": estudiante.racha_dias,
        "puntos_totales": estudiante.puntos_totales,
        "total_intentos": total_intentos,
        "plan_estudio": diagnostico["plan_estudio"],
        "dominio_temas": diagnostico["dominio_temas"],
        "errores_detallados": diagnostico["errores_detallados"],
        "perfil_velocidad": diagnostico["perfil_velocidad"],
        "diagnostico": diagnostico,
        "cursos_inscritos": cursos_inscritos,
        "seccion_actual": seccion_norm,
    }
    return perfil_estudiante, contexto_texto


def _construir_contexto_docente_asistente(
    db: Session,
    user: AccountUser,
    curso_id: Optional[int],
    seccion_actual: Optional[str],
) -> tuple[dict, str]:
    curso_filtro_obj = None
    if curso_id is not None:
        # Estricto RBAC: un docente solo puede consultar sus propios cursos (403 si es de otro, 404 si no existe)
        curso_filtro_obj = _curso_o_error(db, curso_id, user)

    cursos_docente = (
        db.query(Curso)
        .filter(Curso.docente_id == user.id, Curso.activo.is_(True))
        .order_by(Curso.id.desc())
        .all()
    )
    cursos_info = [
        {
            "id": c.id,
            "nombre": c.nombre,
            "paralelo": c.paralelo,
            "periodo": c.periodo,
            "matriculados": db.query(Matricula).filter(Matricula.curso_id == c.id).count(),
        }
        for c in cursos_docente
    ]

    if curso_filtro_obj is not None:
        ids = cursos_svc.ids_matriculados(db, curso_filtro_obj.id)
    else:
        ids = sorted(_ids_estudiantes_de_docente(db, user.id))

    intentos_por_est = _intentos_por_estudiantes(db, ids)
    resumenes = [
        r for r in (_resumen_individual(db, sid, intentos_por_est.get(sid, [])) for sid in ids)
        if r is not None
    ]
    diagnostico_curso = StudentAnalytics.analizar_curso(resumenes, intentos_por_est)

    alertas = []
    sin_actividad = []
    perfiles_vel = {"impulsivos": 0, "bloqueados": 0, "fluidos": 0, "reflexivos": 0, "equilibrados": 0}
    mapa_vel = {
        "impulsivo": "impulsivos",
        "bloqueado": "bloqueados",
        "fluido": "fluidos",
        "reflexivo": "reflexivos",
        "equilibrado": "equilibrados",
    }
    for r in resumenes:
        intentos_est = intentos_por_est.get(r["student_id"], [])
        errores_det = StudentAnalytics.analizar_errores_detallado(intentos_est)
        perfil_vel = r.get("perfil_velocidad") or StudentAnalytics.analizar_perfil_velocidad(intentos_est)
        clave_vel = mapa_vel.get((perfil_vel or {}).get("perfil"))
        if clave_vel:
            perfiles_vel[clave_vel] += 1
        evaluacion = StudentAnalytics.evaluar_riesgo_estudiante(r, intentos_est, errores_det, perfil_vel)
        if not evaluacion:
            continue
        item = {
            **r,
            "tipo_alerta": evaluacion["tipo"],
            "severidad": evaluacion["severidad"],
            "puntaje_riesgo": evaluacion["puntaje_riesgo"],
            "motivos": evaluacion["motivos"],
            "razones": evaluacion["razones"],
            "accion_sugerida": evaluacion["accion_sugerida"],
        }
        if evaluacion["tipo"] == "sin_actividad":
            sin_actividad.append(item)
        else:
            alertas.append(item)

    alertas.sort(key=lambda a: (-a["puntaje_riesgo"], a["promedio"]))
    resumen_severidad = {
        "alta": sum(1 for a in alertas if a["severidad"] == "alta"),
        "media": sum(1 for a in alertas if a["severidad"] == "media"),
        "baja": sum(1 for a in alertas if a["severidad"] == "baja"),
    }

    curso_filtro_info = (
        {
            "id": curso_filtro_obj.id,
            "nombre": curso_filtro_obj.nombre,
            "paralelo": curso_filtro_obj.paralelo,
            "periodo": curso_filtro_obj.periodo,
        }
        if curso_filtro_obj is not None
        else None
    )

    seccion_norm = normalizar_seccion(seccion_actual, rol="docente")
    cuestionarios_resumen = _resumen_cuestionarios_asistente(db, user)
    juegos_resumen = _resumen_juegos_asistente(db, user)
    periodos_resumen = _resumen_periodos_asistente(db)
    cursos_resumen = _resumen_cursos_asistente(db, user)

    contexto_parts = ["Rol: docente"]
    if curso_filtro_info:
        contexto_parts.append(f"Curso: {curso_filtro_info['nombre']}")
    else:
        contexto_parts.append(f"Cursos activos: {len(cursos_info)}")
    contexto_parts.append(
        f"Evaluados: {diagnostico_curso['estudiantes_evaluados']}/{len(resumenes)}"
    )
    contexto_parts.append(f"Promedio: {diagnostico_curso['promedio_curso']}")
    contexto_parts.append(f"Alertas: {len(alertas)} (alta: {resumen_severidad['alta']})")
    if diagnostico_curso["dominio_temas"]:
        peor = diagnostico_curso["dominio_temas"][0]
        contexto_parts.append(f"Tema más débil: {peor['tema']} ({peor['promedio']})")
    if seccion_actual:
        contexto_parts.append(f"Sección: {seccion_norm}")

    contexto_rol = {
        "usuario": user.username,
        "curso_filtro": curso_filtro_info,
        "cursos": cursos_info,
        "total_estudiantes": len(resumenes),
        "estudiantes_evaluados": diagnostico_curso["estudiantes_evaluados"],
        "estudiantes_sin_intentos": diagnostico_curso["estudiantes_sin_intentos"],
        "promedio_curso": diagnostico_curso["promedio_curso"],
        "alertas": alertas,
        "estudiantes_sin_actividad": sin_actividad,
        "resumen_severidad": resumen_severidad,
        "dominio_temas": diagnostico_curso["dominio_temas"],
        "grupos_refuerzo": diagnostico_curso["grupos_refuerzo"],
        "participacion": diagnostico_curso["participacion"],
        "perfiles_velocidad": perfiles_vel,
        "destacados": diagnostico_curso["destacados"],
        "recomendaciones_docente": diagnostico_curso["recomendaciones_docente"],
        "cuestionarios_resumen": cuestionarios_resumen,
        "juegos_resumen": juegos_resumen,
        "periodos_resumen": periodos_resumen,
        "cursos_resumen": cursos_resumen,
        "seccion_actual": seccion_norm,
    }
    return contexto_rol, " | ".join(contexto_parts)


def _construir_contexto_admin_asistente(
    db: Session,
    user: AccountUser,
    engine,
    seccion_actual: Optional[str],
) -> tuple[dict, str]:
    seccion_norm = normalizar_seccion(seccion_actual, rol="admin")
    vigente = periodos_svc.obtener_vigente(db)
    periodos_resumen = _resumen_periodos_asistente(db)
    total_periodos = periodos_resumen["total"]
    periodos_activos = periodos_resumen["activos"]
    periodos_cerrados = periodos_resumen["cerrados"]

    cursos_resumen = _resumen_cursos_asistente(db, user)
    cursos_totales = cursos_resumen["total"]
    cursos_activos = cursos_resumen["activos"]

    cuestionarios_resumen = _resumen_cuestionarios_asistente(db, user)
    juegos_resumen = _resumen_juegos_asistente(db, user)
    integraciones_resumen = _resumen_integraciones_asistente(db)

    total_docentes = db.query(AccountUser).filter(AccountUser.role == "docente").count()
    docentes_activos = db.query(AccountUser).filter(
        AccountUser.role == "docente", AccountUser.activo.is_(True)
    ).count()
    total_admins = db.query(AccountUser).filter(AccountUser.role == "admin").count()

    perfiles = db.query(StudentProfile).all()
    ids = [p.student_id for p in perfiles]
    total_estudiantes = len(ids)
    total_intentos = db.query(AttemptHistory).count()

    intentos_por_est = _intentos_por_estudiantes(db, ids)
    resumenes = [
        r for r in (_resumen_individual(db, sid, intentos_por_est.get(sid, [])) for sid in ids)
        if r is not None
    ]
    diag_global = StudentAnalytics.analizar_curso(resumenes, intentos_por_est)

    alertas = []
    sin_actividad = 0
    perfiles_vel = {"impulsivos": 0, "bloqueados": 0, "fluidos": 0, "reflexivos": 0, "equilibrados": 0}
    mapa_vel = {
        "impulsivo": "impulsivos",
        "bloqueado": "bloqueados",
        "fluido": "fluidos",
        "reflexivo": "reflexivos",
        "equilibrado": "equilibrados",
    }
    for r in resumenes:
        intentos_est = intentos_por_est.get(r["student_id"], [])
        errores_det = StudentAnalytics.analizar_errores_detallado(intentos_est)
        perfil_vel = r.get("perfil_velocidad") or StudentAnalytics.analizar_perfil_velocidad(intentos_est)
        clave_vel = mapa_vel.get((perfil_vel or {}).get("perfil"))
        if clave_vel:
            perfiles_vel[clave_vel] += 1
        evaluacion = StudentAnalytics.evaluar_riesgo_estudiante(r, intentos_est, errores_det, perfil_vel)
        if not evaluacion:
            continue
        if evaluacion["tipo"] == "sin_actividad":
            sin_actividad += 1
        else:
            alertas.append({
                "student_id": r["student_id"],
                "usuario": r.get("usuario"),
                "nombre": r.get("nombre") or r.get("usuario") or r["student_id"],
                "promedio": r["promedio"],
                "severidad": evaluacion["severidad"],
                "puntaje_riesgo": evaluacion["puntaje_riesgo"],
                "accion_sugerida": evaluacion["accion_sugerida"],
            })
    alertas.sort(key=lambda a: (-a["puntaje_riesgo"], a["promedio"]))

    ia_status = engine.get_status()
    periodo_info = (
        {
            "id": vigente.id,
            "nombre": vigente.nombre,
            "fecha_inicio": vigente.fecha_inicio,
            "fecha_fin": vigente.fecha_fin,
        }
        if vigente
        else None
    )

    alertas_globales = {
        "total_alertas": len(alertas),
        "alta": sum(1 for a in alertas if a["severidad"] == "alta"),
        "media": sum(1 for a in alertas if a["severidad"] == "media"),
        "baja": sum(1 for a in alertas if a["severidad"] == "baja"),
        "sin_actividad": sin_actividad,
        "top_riesgo": alertas[:5],
    }

    contexto_parts = [
        "Rol: admin",
        f"Período: {periodo_info['nombre'] if periodo_info else 'sin vigente'}",
        f"Cursos activos: {cursos_activos}/{cursos_totales}",
        f"Docentes: {docentes_activos}/{total_docentes}",
        f"Estudiantes: {total_estudiantes}",
        f"Cuestionarios: {cuestionarios_resumen['total']}",
        f"Partidas: {juegos_resumen['total']}",
        f"Alertas: {alertas_globales['total_alertas']}",
        f"IA: {ia_status['modo_actual']}",
    ]
    if seccion_actual:
        contexto_parts.append(f"Sección: {seccion_norm}")

    contexto_rol = {
        "usuario": user.username,
        "periodo_vigente": periodo_info,
        "total_periodos": total_periodos,
        "periodos_activos": periodos_activos,
        "periodos_cerrados": periodos_cerrados,
        "periodos_resumen": periodos_resumen,
        "cursos_activos": cursos_activos,
        "cursos_totales": cursos_totales,
        "cursos_resumen": cursos_resumen,
        "cuestionarios_resumen": cuestionarios_resumen,
        "juegos_resumen": juegos_resumen,
        "integraciones_resumen": integraciones_resumen,
        "palabras_prohibidas": integraciones_resumen["palabras_prohibidas"],
        "total_docentes": total_docentes,
        "docentes_activos": docentes_activos,
        "total_admins": total_admins,
        "total_estudiantes": total_estudiantes,
        "estudiantes_evaluados": diag_global["estudiantes_evaluados"],
        "estudiantes_sin_intentos": diag_global["estudiantes_sin_intentos"],
        "total_intentos": total_intentos,
        "promedio_global": diag_global["promedio_curso"],
        "alertas": alertas,
        "alertas_globales": alertas_globales,
        "dominio_temas": diag_global["dominio_temas"],
        "temas_debiles_globales": diag_global["dominio_temas"][:5],
        "grupos_refuerzo": diag_global["grupos_refuerzo"],
        "participacion": diag_global["participacion"],
        "perfiles_velocidad": perfiles_vel,
        "recomendaciones_docente": diag_global["recomendaciones_docente"],
        "ia_status": ia_status,
        "seccion_actual": seccion_norm,
    }
    return contexto_rol, " | ".join(contexto_parts)


@app.post(
    "/asistente/mensaje",
    response_model=AsistenteMensajeResponse,
    dependencies=[Depends(_rate_limit("asistente", 30, 60))],
)
def asistente_mensaje(
    request: AsistenteMensajeRequest,
    user: AccountUser = Depends(require_sesion),
    db: Session = Depends(get_db),
):
    """Asistente multi-rol con memoria conversacional (estudiante, docente y admin)."""
    if user.role == "estudiante" and user.debe_cambiar_password:
        raise HTTPException(status_code=403, detail=MENSAJE_CAMBIAR_PASSWORD)

    mensaje = request.mensaje.strip()
    if not mensaje:
        raise HTTPException(status_code=422, detail="El mensaje no puede estar vacío")

    engine = get_ai_engine(db)

    # Construir contexto ANTES de persistir el turno para que un curso_id inválido (403/404) no ensucie el historial.
    if user.role == "estudiante":
        contexto_rol, contexto_texto = _construir_contexto_estudiante_asistente(
            db, user, request.seccion_actual
        )
    elif user.role == "docente":
        contexto_rol, contexto_texto = _construir_contexto_docente_asistente(
            db, user, request.curso_id, request.seccion_actual
        )
    elif user.role == "admin":
        contexto_rol, contexto_texto = _construir_contexto_admin_asistente(
            db, user, engine, request.seccion_actual
        )
    else:
        raise HTTPException(status_code=403, detail="Rol no autorizado para el asistente")

    conv_key = _clave_conversacion_usuario(user)

    db.add(AgentMessage(
        student_id=conv_key,
        rol="user",
        mensaje=mensaje,
        fecha=datetime.utcnow(),
    ))
    db.commit()

    historial_db = (
        db.query(AgentMessage)
        .filter(AgentMessage.student_id == conv_key)
        .order_by(AgentMessage.fecha.desc(), AgentMessage.id.desc())
        .limit(8)
        .all()
    )
    historial = [
        {"rol": item.rol, "mensaje": item.mensaje}
        for item in reversed(historial_db)
    ]

    resultado = engine.generate_assistant_response(
        mensaje=mensaje,
        rol=user.role,
        contexto_rol=contexto_rol,
        historial=historial,
        contexto_texto=contexto_texto,
    )

    db.add(AgentMessage(
        student_id=conv_key,
        rol="assistant",
        mensaje=resultado["respuesta"],
        fecha=datetime.utcnow(),
    ))
    db.commit()

    return AsistenteMensajeResponse(
        respuesta=resultado["respuesta"],
        fuente=resultado["fuente"],
        rol=user.role,
        historial_usado=len(historial),
        contexto=contexto_texto,
        prompt_personalizado=bool(engine.system_prompt_custom),
    )


@app.delete("/asistente/historial")
def limpiar_historial_asistente(
    user: AccountUser = Depends(require_sesion),
    db: Session = Depends(get_db),
):
    """Limpia la memoria conversacional del usuario autenticado (nueva conversación)."""
    if user.role == "estudiante" and user.debe_cambiar_password:
        raise HTTPException(status_code=403, detail=MENSAJE_CAMBIAR_PASSWORD)

    conv_key = _clave_conversacion_usuario(user)
    eliminados = (
        db.query(AgentMessage)
        .filter(AgentMessage.student_id == conv_key)
        .delete(synchronize_session=False)
    )
    db.commit()
    return {"detail": "Historial limpiado", "eliminados": eliminados}



# ============ CARGA MASIVA DE RESULTADOS (EXCEL/CSV, docente/admin) ============


PLANTILLA_CARGA = Path(__file__).resolve().parent / "plantilla_carga_resultados.xlsx"
CARGA_MASIVA_MAX_BYTES = 5 * 1024 * 1024  # 5 MB
CARGA_MASIVA_MAX_FILAS = 2000
CARGA_MASIVA_MAX_FILAS_ESCANEADAS = 10000


def _construir_plantilla_resultados() -> bytes:
    """Genera la plantilla .xlsx para carga masiva de resultados con hojas 'Resultados' e 'Instrucciones'."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill

    libro = Workbook()
    hoja = libro.active
    hoja.title = "Resultados"
    columnas = ["usuario", "cedula", "materia", "tema", "puntaje", "tiempo_respuesta", "errores", "fecha"]
    hoja.append(columnas)
    relleno = PatternFill("solid", start_color="3D6B52", end_color="3D6B52")
    for celda in hoja[1]:
        celda.font = Font(bold=True, color="FFFFFF")
        celda.fill = relleno
        celda.alignment = Alignment(horizontal="center", vertical="center")
    hoja.freeze_panes = "A2"
    for letra, ancho in zip("ABCDEFGH", (18, 16, 22, 24, 12, 18, 28, 14)):
        hoja.column_dimensions[letra].width = ancho
    for fila in range(2, CARGA_MASIVA_MAX_FILAS + 2):
        hoja.cell(row=fila, column=2).number_format = "@"

    ayuda = libro.create_sheet("Instrucciones")
    ayuda.column_dimensions["A"].width = 18
    ayuda.column_dimensions["B"].width = 16
    ayuda.column_dimensions["C"].width = 64
    ayuda.column_dimensions["D"].width = 26
    ayuda.append(["Carga masiva de resultados"])
    ayuda["A1"].font = Font(bold=True, size=14)
    ayuda.append([])
    ayuda.append(["Llena la hoja «Resultados» (una fila por intento), guarda el archivo y súbelo en la pestaña Carga masiva."])
    ayuda.append([])
    ayuda.append(["Columna", "Obligatorio", "Formato", "Ejemplo"])
    for celda in ayuda[5]:
        celda.font = Font(bold=True, color="FFFFFF")
        celda.fill = relleno
    for fila in (
        ["usuario", "Sí (o cédula)", "Usuario del estudiante registrado (sin distinguir mayúsculas). Basta con llenar usuario O cédula.", "mperez"],
        ["cedula", "Sí (o usuario)", "Cédula de 10 dígitos del estudiante registrado. Opcional si ya indicaste usuario.", "1710034065"],
        ["materia", "Sí", "Nombre de la materia o asignatura.", "Matemáticas"],
        ["tema", "Sí", "Tema evaluado en la actividad o quiz.", "Ecuaciones"],
        ["puntaje", "Sí", "Número entre 0 y 100.", "85"],
        ["tiempo_respuesta", "No", "Tiempo promedio en segundos (opcional).", "42.5"],
        ["errores", "No", "Temas o errores separados por coma (opcional).", "Signos, Despeje"],
        ["fecha", "No", "Formato YYYY-MM-DD (opcional; si se omite usa la fecha actual).", "2026-03-15"],
    ):
        ayuda.append(fila)
    for fila in ayuda.iter_rows(min_row=6, max_row=13):
        fila[2].alignment = Alignment(wrap_text=True, vertical="top")
    ayuda.append([])
    ayuda.append(["Ejemplo (no se importa; la importación solo lee la hoja «Resultados»)"])
    ayuda[ayuda.max_row][0].font = Font(bold=True)
    ayuda.append(columnas)
    for celda in ayuda[ayuda.max_row]:
        celda.font = Font(bold=True)
    ayuda.append(["mperez", "", "Matemáticas", "Ecuaciones", 85, 42.5, "Signos, Despeje", "2026-03-15"])
    ayuda.append(["", "1710034065", "Historia", "Independencia", 92, 30, "", ""])

    buffer = io.BytesIO()
    libro.save(buffer)
    return buffer.getvalue()


@app.get("/docente/carga-masiva/plantilla", dependencies=[Depends(require_docente)])
def descargar_plantilla_carga():
    """Plantilla de Excel para la carga masiva de resultados (usa usuario o cédula)."""
    return Response(
        content=_construir_plantilla_resultados(),
        media_type=estudiantes_carga.XLSX_MIME,
        headers={"Content-Disposition": 'attachment; filename="plantilla_carga_resultados.xlsx"'},
    )


def _valor_fila(fila: dict, columna: str):
    """Busca el valor de una columna por nombre, case-insensitive y sin tildes."""
    objetivo = estudiantes_carga._encabezado(columna)
    for key, value in fila.items():
        if key and estudiantes_carga._encabezado(key) == objetivo:
            return value
    return None


def _leer_filas_archivo(filename: str, contenido: bytes) -> list:
    """Parsea un .xlsx o .csv y devuelve una lista de dicts (una por fila, header -> valor)."""
    if len(contenido) > CARGA_MASIVA_MAX_BYTES:
        raise ValueError("El archivo es demasiado grande (máximo 5 MB)")
    if not contenido:
        raise ValueError("El archivo está vacío")

    extension = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""

    if extension == "xlsx":
        import openpyxl

        try:
            libro = openpyxl.load_workbook(io.BytesIO(contenido), data_only=True)
        except Exception:
            raise ValueError("No se pudo leer el archivo: no parece un .xlsx válido")
        hoja = libro["Resultados"] if "Resultados" in libro.sheetnames else libro.active
        if hoja is None:
            raise ValueError("El archivo Excel no contiene hojas válidas")
        filas_iter = hoja.iter_rows(values_only=True)
        headers = [str(h).strip() if h is not None else "" for h in (next(filas_iter, None) or [])]
        filas = []
        for escaneadas, fila in enumerate(filas_iter, start=1):
            if escaneadas > CARGA_MASIVA_MAX_FILAS_ESCANEADAS:
                raise ValueError("El archivo tiene demasiadas filas")
            if fila is None or all(v is None or str(v).strip() == "" for v in fila):
                continue
            filas.append({headers[i]: fila[i] for i in range(len(headers)) if i < len(fila)})
            if len(filas) > CARGA_MASIVA_MAX_FILAS:
                raise ValueError(f"El archivo supera el máximo de {CARGA_MASIVA_MAX_FILAS} filas con datos")
        return filas

    if extension == "csv":
        try:
            texto = contenido.decode("utf-8-sig")
        except UnicodeDecodeError:
            try:
                texto = contenido.decode("latin-1")
            except Exception:
                raise ValueError("No se pudo decodificar el archivo CSV")
        if not texto.strip():
            raise ValueError("El archivo está vacío")
        primera = texto.splitlines()[0]
        delimitador = ";" if primera.count(";") > primera.count(",") else ","
        try:
            filas = []
            for fila in csv.DictReader(io.StringIO(texto), delimiter=delimitador):
                if not fila or all(v is None or str(v).strip() == "" for v in fila.values()):
                    continue
                filas.append(dict(fila))
                if len(filas) > CARGA_MASIVA_MAX_FILAS:
                    raise ValueError(f"El archivo supera el máximo de {CARGA_MASIVA_MAX_FILAS} filas con datos")
            return filas
        except ValueError:
            raise
        except Exception:
            raise ValueError("No se pudo leer el archivo CSV")

    raise ValueError(f"Extensión de archivo no soportada: .{extension or '(sin extensión)'}. Usa .xlsx o .csv")


def _external_event_id_determinista(filename: str, numero_fila: int, student_id: str) -> str:
    """
    external_event_id estable derivado de (nombre de archivo, número de fila, student_id):
    subir el mismo archivo dos veces genera los mismos IDs, y el dedupe ya existente en
    procesar_intento (constraint único + chequeo de evento repetido) evita duplicar intentos.
    """
    base = f"carga-manual:{filename}:{numero_fila}:{student_id}"
    return hashlib.sha256(base.encode("utf-8")).hexdigest()


@app.post("/docente/carga-masiva")
def carga_manual_upload(
    archivo: UploadFile = File(...),
    curso_id: Optional[int] = Query(None, description="Si se indica, solo se aceptan filas de estudiantes matriculados en ese curso"),
    user: AccountUser = Depends(require_docente),
    db: Session = Depends(get_db),
):
    """
    Carga masiva de resultados de un quiz exportado a Excel/CSV.
    Procesa fila por fila y es tolerante a fallos parciales: una fila inválida se reporta
    como error pero no aborta el resto del archivo.
    Columnas esperadas (case-insensitive): usuario o cedula (o student_id legado),
    nombre (opcional), materia, tema, puntaje, tiempo_respuesta (opcional),
    errores (opcional, separados por coma), fecha (opcional, formato YYYY-MM-DD).
    """
    matriculados = None
    permitidos = None
    if curso_id is not None:
        _curso_o_error(db, curso_id, user)
        matriculados = set(cursos_svc.ids_matriculados(db, curso_id))
    elif user.role != "admin":
        permitidos = _ids_estudiantes_de_docente(db, user.id)

    alcance_docente = matriculados if matriculados is not None else permitidos
    msg_fuera_alcance = (
        "El estudiante no está matriculado en el curso indicado"
        if matriculados is not None
        else "El estudiante no pertenece a ninguno de tus cursos"
    )

    def _visible(cuenta):
        if cuenta is None:
            return None
        if user.role != "admin" and auth.student_id_de_usuario(cuenta.username) not in alcance_docente:
            return None
        return cuenta

    contenido = archivo.file.read(CARGA_MASIVA_MAX_BYTES + 1)
    if len(contenido) > CARGA_MASIVA_MAX_BYTES:
        raise HTTPException(status_code=400, detail="El archivo es demasiado grande (máximo 5 MB)")
    try:
        filas = _leer_filas_archivo(archivo.filename or "", contenido)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    errores_reporte = []
    exitosas = 0

    for indice, fila in enumerate(filas, start=1):
        try:
            usuario_crudo = _valor_fila(fila, "usuario")
            cedula_cruda = _valor_fila(fila, "cedula")
            student_id_crudo = _valor_fila(fila, "student_id")
            materia = _valor_fila(fila, "materia")
            tema = _valor_fila(fila, "tema")
            puntaje = _valor_fila(fila, "puntaje")

            usuario_txt = str(usuario_crudo).strip() if usuario_crudo is not None else ""
            cedula_txt = estudiantes_carga.normalizar_cedula(cedula_cruda)
            student_id_txt = str(student_id_crudo).strip() if student_id_crudo is not None else ""

            nombre = _valor_fila(fila, "nombre")
            nombre_resuelto = str(nombre).strip() if nombre and str(nombre).strip() else None

            if usuario_txt or cedula_txt:
                cuenta_u = _visible(integraciones.buscar_estudiante(db, usuario_txt, None)) if usuario_txt else None
                cuenta_c = _visible(integraciones.buscar_estudiante(db, None, cedula_txt)) if cedula_txt else None
                if usuario_txt and cedula_txt:
                    if cuenta_u is None and cuenta_c is None:
                        raise ValueError(
                            msg_fuera_alcance
                            if user.role != "admin"
                            else "No se encontró ningún estudiante registrado con el usuario o la cédula indicados"
                        )
                    if cuenta_u is None or cuenta_c is None or cuenta_u.id != cuenta_c.id:
                        raise ValueError("El usuario y la cédula no corresponden al mismo estudiante")
                    cuenta = cuenta_u
                else:
                    cuenta = cuenta_u if usuario_txt else cuenta_c
                    if cuenta is None:
                        raise ValueError(
                            msg_fuera_alcance
                            if user.role != "admin"
                            else "No se encontró ningún estudiante registrado con el usuario o la cédula indicados"
                        )
                student_id = auth.student_id_de_usuario(cuenta.username)
                if matriculados is not None and student_id not in matriculados:
                    raise ValueError("El estudiante no está matriculado en el curso indicado")
                perfil = _perfil_estudiante(db, cuenta)
                if not nombre_resuelto:
                    nombre_resuelto = perfil.nombre
            elif student_id_txt:
                student_id = student_id_txt
                if matriculados is not None and student_id not in matriculados:
                    raise ValueError("El estudiante no está matriculado en el curso indicado")
                if permitidos is not None and student_id not in permitidos:
                    raise ValueError("El estudiante no pertenece a ninguno de tus cursos")
            else:
                raise ValueError("Debes indicar usuario, cédula o student_id")

            if not materia or not str(materia).strip():
                raise ValueError("materia es obligatoria")
            if not tema or not str(tema).strip():
                raise ValueError("tema es obligatorio")
            if puntaje is None or str(puntaje).strip() == "":
                raise ValueError("puntaje es obligatorio")

            tiempo_respuesta_crudo = _valor_fila(fila, "tiempo_respuesta")
            tiempo_respuesta = (
                float(str(tiempo_respuesta_crudo).strip())
                if tiempo_respuesta_crudo is not None and str(tiempo_respuesta_crudo).strip() != ""
                else None
            )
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
                nombre=nombre_resuelto,
                puntaje=float(puntaje),
                tiempo_respuesta=tiempo_respuesta,
                errores=errores_lista,
                tema=str(tema).strip(),
                materia=str(materia).strip(),
                external_event_id=str(external_event_id).strip(),
                fecha=fecha,
            )
            # Reusa _procesar_intento_con_idempotencia (y no _procesar_intento directo) para
            # heredar el mismo dedupe por external_event_id que ya usa /estudiante/intento.
            _procesar_intento_con_idempotencia(intento, db, origen="carga_masiva")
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



# ============ SPA (frontend/dist) ============
# Registrado AL FINAL: así ninguna ruta de API/WS queda tapada por el fallback.
# Con el build presente, `/` sirve la SPA (la info JSON del servidor vive en GET /api/info)
# y el link público `/juego/{pin}` cae en el fallback de index.html.

FRONTEND_DIST = Path(__file__).resolve().parent / "frontend" / "dist"

# Primer segmento de las rutas de API: el fallback de la SPA NUNCA responde ahí
# (un GET a un endpoint solo-POST debe seguir dando 405/404, no el index.html).
_PREFIJOS_API = {
    "api", "auth", "admin", "docente", "estudiante", "chatbot", "asistente", "integraciones",
    "sistema", "juegos", "periodos", "ws", "docs", "redoc", "openapi.json",
}


def _montar_spa(aplicacion: FastAPI, dist_dir: Path) -> bool:
    """Monta `/assets` y el fallback GET -> index.html si existe el build. Devuelve si montó."""
    index = dist_dir / "index.html"
    if not index.is_file():
        return False
    if (dist_dir / "assets").is_dir():
        aplicacion.mount("/assets", StaticFiles(directory=dist_dir / "assets"), name="spa-assets")
    raiz = dist_dir.resolve()

    @aplicacion.get("/{ruta:path}", include_in_schema=False)
    def spa_fallback(ruta: str):
        if ruta.split("/", 1)[0] in _PREFIJOS_API:
            raise HTTPException(status_code=404, detail="Not Found")
        if ruta:
            archivo = (raiz / ruta).resolve()
            if archivo.is_file() and raiz in archivo.parents:  # archivos del build (favicon, etc.)
                return FileResponse(archivo)
        return FileResponse(index)

    return True


if not _montar_spa(app, FRONTEND_DIST):
    # Sin build del frontend: `/` conserva el JSON informativo de siempre.
    app.add_api_route("/", root, methods=["GET"], include_in_schema=False)


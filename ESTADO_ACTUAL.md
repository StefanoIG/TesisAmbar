# Estado actual del proyecto (rama `main`)

Bitácora técnica de referencia rápida (actualizada al 2026-12-15). Resume la arquitectura, el contrato real de la API, las tablas y las pantallas del prototipo. Para pendientes y limitaciones conocidas ver `PENDIENTES.md`.

## Resumen ejecutivo del sistema

- **Backend**: FastAPI + SQLAlchemy (`main.py`, `database.py`, `models.py`, `schemas.py`, `auth.py`, `periodos.py`, `cursos.py`, `cuestionarios.py`, `estudiantes_carga.py`, `integraciones.py`, `analytics.py`, `ai_engine.py`).
- **Frontend**: SPA en React + Vite + Tailwind en `frontend/` (el backend sirve `frontend/dist` cuando existe; información pública básica en `GET /api/info`).
- **Roles y seguridad**: `estudiante` (registro público o alta por Excel), `docente` y `admin` (el admin crea/gestiona docentes). Rate limiting en memoria (`InMemoryRateLimiter`, controlado por `RATE_LIMIT_ENABLED`), CORS con orígenes explícitos (`CORS_ORIGINS`, sin `*` ni `null`), restablecimiento de contraseñas desde docente/admin y cambio forzado de clave temporal. El mecanismo antiguo de `X-Device-Key` fue eliminado.
- **Capacidades principales**:
  - Gestión de **períodos académicos** y **cursos** (código de inscripción, archivado/restauración, matrícula individual y carga masiva de estudiantes desde Excel/CSV con validación de cédula ecuatoriana).
  - **Estudio de cuestionarios** del docente y **juego en vivo** propio (PIN, WebSockets, consola de lanzamiento y persistencia automática al cerrar la partida).
  - **Motor determinista de diagnóstico pedagógico** (`analytics.py` / `ai_engine.py`): dominio por tema, análisis detallado de errores, perfil de velocidad, plan de estudio priorizado, evaluación de riesgo y grupos de refuerzo.
  - **Asistente contextual multi-rol** (`AsistenteDrawer.jsx`, `POST /asistente/mensaje`, `DELETE /asistente/historial`) con memoria conversacional por usuario, contexto por pantalla/curso y **prompt base del sistema editable** por el admin.
  - **Carga masiva de resultados** (Excel/CSV) e **integraciones externas** (Kahoot/Quizizz/Classcraft) como interfaces receptoras preparadas, apagadas por defecto y controladas por el admin.
- **Verificación actual**: 238 tests de backend (+ 136 subtests) en verde sobre SQLite en memoria y `npm run build` de producción en verde.

---

## Contrato del backend

### Sesión, roles y protección contra abuso
- **Rate limiting** (`InMemoryRateLimiter` en `main.py`, ventana deslizante por IP, deshabilitado automáticamente bajo `TESTING`/`PYTEST_CURRENT_TEST` salvo que `RATE_LIMIT_ENABLED` lo fuerce):
  - `POST /auth/login`: 15 req / 60 s.
  - `POST /auth/registro`: 10 req / 60 s.
  - `GET /juegos/{pin}`: 60 req / 60 s.
  - `POST /chatbot/mensaje`: 30 req / 60 s.
  - `POST /asistente/mensaje`: 30 req / 60 s.
  - Al exceder el límite responde `429` con cabecera `Retry-After`.
- **Token de sesión**: `POST /auth/login` o `POST /auth/registro` → `{token, role, username, nombre?, student_id?, debe_cambiar_password}`. Se envía como `Authorization: Bearer <token>`. TTL: 12 h.
- **`POST /auth/registro`** (público): `{nombre, usuario, password, codigo_curso?}`. Usuario 3-30 `[a-z0-9._-]` (guardado en minúscula), password ≥ 6, nombre obligatorio. 422 con mensaje en español; 409 si el usuario ya existe (incluyendo docentes/admin). Crea cuenta + `StudentProfile` con `student_id = "est-<usuario>"` e inicia sesión. Si incluye `codigo_curso` (sin distinguir mayúsculas) matricula en la misma operación; un código inexistente o de un curso archivado responde 422 y no crea la cuenta.
- **`GET /auth/me`** (cualquier rol), **`POST /auth/logout`**.
- **`POST /auth/cambiar-password`** (cualquier rol): `{password_actual, password_nueva}` (nueva ≥ 6 y distinta de la actual → 422; actual incorrecta → 400); apaga `debe_cambiar_password`. Mientras la bandera esté en `true`, las rutas de estudiante, estadísticas/historial, asistente y WebSocket de partidas responden `403 {"detail": "Debes cambiar tu contraseña temporal"}`; solo `/auth/cambiar-password`, `/auth/me` y `/auth/logout` quedan habilitadas.
- **RBAC**: `401` sin sesión válida; `403` si el rol no corresponde (`require_docente` = docente o admin, `require_admin`, `require_estudiante`, `require_sesion`).

### Estudiante
- El `student_id` se obtiene siempre de la sesión del estudiante (se ignora cualquier valor en body/query).
- `POST /estudiante/inicio` → perfil del estudiante.
- `POST /estudiante/intento` (y `POST /chatbot`, ruta legacy oculta en OpenAPI): `{puntaje, tiempo_respuesta?, errores?, tema?, materia?}` → feedback adaptativo y diagnóstico.
- `POST /chatbot/mensaje` `{mensaje}` → `{student_id, respuesta, fuente, historial_usado, contexto}` (chat estudiantil tradicional).
- `GET /estudiante/historial` y `GET /estudiante/estadisticas`: el estudiante consulta sus propios datos; docente/admin envían `?student_id=` (422 si falta, 404 si no existe, 403 si el docente consulta un estudiante fuera de sus cursos). `ultimos_intentos` incluye `origen` (`juego_en_vivo`, `carga_masiva`, `kahoot`, etc.) y la respuesta incluye el objeto completo `diagnostico`.
- `POST /estudiante/cursos/unirse {codigo}` → `{curso:{id,nombre,paralelo,periodo,docente}, ya_matriculado}` (idempotente; 404 inexistente, 409 curso archivado).
- `GET /estudiante/cursos` → `[{id, nombre, paralelo, periodo, activo, docente, fecha_matricula}]`.

### Asistente contextual multi-rol
- **`POST /asistente/mensaje`** (cualquier rol autenticado; bloqueado con 403 si estudiante tiene `debe_cambiar_password`):
  - Body: `{mensaje, curso_id?, seccion_actual?}`.
  - Respuesta: `{respuesta, fuente, rol, historial_usado, contexto, prompt_personalizado}`.
  - Construye contexto en vivo según el rol antes de persistir el turno:
    - **Estudiante**: perfil, intentos recientes, cursos inscritos, diagnóstico pedagógico completo (`plan_estudio`, `dominio_temas`, `errores_detallados`, `perfil_velocidad`) y pantalla actual.
    - **Docente**: cursos activos (con filtro opcional `curso_id` validado por RBAC: 403 ajeno, 404 inexistente), diagnósticos del curso, alertas, grupos de refuerzo, cuestionarios, partidas y pantalla actual.
    - **Admin**: estado global de períodos, cursos, docentes, estudiantes, alertas globales, integraciones, moderación, estado del motor IA/prompt y pantalla actual.
  - Usa memoria conversacional (últimos 8 mensajes en `agent_messages`) separada por clave de usuario (`student_id` para estudiantes, `staff_{user_id}` para docentes/admin).
- **`DELETE /asistente/historial`**: elimina el historial conversacional del usuario autenticado (`{detail, eliminados}`).

### Períodos académicos (`periodos.py`)
- Se siembra automáticamente un período vigente inicial (`YYYY-1` o `YYYY-2`) al arrancar si la tabla está vacía, vinculando cursos heredados cuyo texto `periodo` coincida (`seed_periodo_inicial`).
- `GET /periodos[?incluir_cerrados=false]` (docente/admin) → `{vigente, periodos:[{id, nombre, fecha_inicio, fecha_fin, es_vigente, activo, cursos, creado_en}]}`.
- `GET /admin/periodos[?incluir_cerrados=true]` (admin).
- `POST /admin/periodos` (201, admin): `{nombre, fecha_inicio?, fecha_fin?, marcar_vigente?}` (fechas `YYYY-MM-DD`, fin ≥ inicio, nombre único sin distinguir mayúsculas → 409).
- `PUT /admin/periodos/{periodo_id}` (admin): actualiza nombre/fechas/vigencia y sincroniza el texto `periodo` de los cursos vinculados.
- `POST /admin/periodos/{periodo_id}/vigente` (admin): marca como vigente y activo (apaga vigencia en el resto).
- `POST /admin/periodos/{periodo_id}/cerrar` y `POST /admin/periodos/{periodo_id}/reabrir` (admin).

### Docente y administración
- **Estudiantes y analítica**:
  - `GET /docente/estudiantes[?curso_id=]` → lista de estudiantes registrados (docente solo ve matriculados en sus cursos; admin ve todos; curso ajeno = 403).
  - `POST /docente/estudiantes/{student_id}/reset-password` → genera contraseña temporal de 8 caracteres, activa `debe_cambiar_password = true` y revoca sesiones activas del estudiante (`{student_id, usuario, password_temporal, debe_cambiar_password}`). Solo admin o docente dueño de un curso donde el estudiante esté matriculado (403 ajeno, 404 inexistente).
  - `GET /docente/resumen-curso[?curso_id=&student_ids=]` y `GET /docente/alertas[?curso_id=&student_ids=]`: acotados a los cursos del docente o al curso elegido; incluyen diagnóstico agregado, perfiles de velocidad, grupos de refuerzo y alertas priorizadas.
- **Carga masiva de resultados**:
  - `GET /docente/carga-masiva/plantilla` (.xlsx con hojas «Resultados» e «Instrucciones»; columnas `usuario, cedula, materia, tema, puntaje, tiempo_respuesta, errores, fecha`).
  - `POST /docente/carga-masiva[?curso_id=]` (multipart `archivo`, .xlsx/.csv, máx. 5 MB / 2 000 filas). Con `curso_id`, las filas de estudiantes no matriculados en ese curso se reportan como error.
- **Cursos**:
  - Serialización: `{id, nombre, paralelo, periodo, periodo_id, periodo_activo, codigo_inscripcion, activo, docente_id, docente, estudiantes, creado_en}`. Código de 6 caracteres sin `0 O 1 I`.
  - `GET /docente/cursos[?incluir_archivados=true&periodo_id=]`, `POST /docente/cursos` (201) `{nombre, paralelo?, periodo?, periodo_id?, docente_id? (solo admin)}` (404 período inexistente, 409 período cerrado).
  - `GET/PUT /docente/cursos/{curso_id}` (PUT parcial), `DELETE /docente/cursos/{curso_id}` (archiva: `activo = false`), `POST /docente/cursos/{curso_id}/restaurar` (reactiva: `activo = true`).
  - `POST /docente/cursos/{curso_id}/regenerar-codigo`, `GET /docente/cursos/{curso_id}/estudiantes`, `DELETE /docente/cursos/{curso_id}/estudiantes/{student_id}`.
  - **Carga masiva de estudiantes por curso**:
    - `GET /docente/cursos/{curso_id}/estudiantes/plantilla` (.xlsx) y `POST /docente/cursos/{curso_id}/estudiantes/carga` (multipart `archivo`, .xlsx/.csv, máx. 500 filas / 2 MB; curso archivado = 409).
    - Columnas: `cedula, nombres, apellidos, correo, usuario`. Valida cédula ecuatoriana de 10 dígitos (provincia 01-24 o 30, 3.er dígito < 6, módulo 10; restaura cero inicial si llega con 9 dígitos). Éxito parcial en una sola transacción. Cuentas nuevas reciben contraseña temporal y `debe_cambiar_password = true`.
    - `GET /docente/cargas-estudiantes/{credenciales_id}/credenciales` → `.xlsx` de **una sola descarga**, solo para el docente que ejecutó la carga, expira a los 30 min (en memoria del proceso).
- **Cuestionarios**:
  - `GET/POST /docente/cuestionarios`, `GET/PUT/DELETE /docente/cuestionarios/{id}`, `POST /docente/cuestionarios/{id}/duplicar` (201).
  - Payload `{titulo, descripcion?, materia?, preguntas:[{enunciado, opciones(2-4), correcta_index, tema?}]}` (hasta 50 preguntas). El cuestionario de ejemplo (`es_ejemplo`) es de solo lectura (403 en PUT/DELETE) y se siembra al arrancar.
- **Historial de partidas**:
  - `GET /docente/juegos[?curso_id=]`, `GET /docente/juegos/{pin}` (incluye ranking, distribución por pregunta y análisis pedagógico de la partida), `GET /docente/juegos/{pin}/exportar` (`.xlsx` con hojas Ranking y Preguntas).
- **Administración**:
  - `GET/POST /admin/docentes`, `PATCH /admin/docentes/{user_id}`.
  - `GET/PUT /admin/config/llm`: configura proveedor (`openai`, `anthropic`, `gemini`, `local_ollama`), modelo, API key, activación (`AI_ENABLED`) y **`ai_system_prompt`** editable (devuelve también `ai_system_prompt_default` y `ai_system_prompt_efectivo`; enviar cadena vacía restaura el prompt por defecto).
  - `GET /sistema/ia` (público): expone estado actual del motor (`modo_actual`, proveedor/modelo si aplica y `ai_system_prompt_custom_activo`).
  - `GET/POST/DELETE /admin/palabras-prohibidas`.

### Integraciones externas (admin, apagadas por defecto)
- Controladas por banderas en `AppConfig` (`integracion_kahoot_habilitada`, `integracion_quizizz_habilitada`, `integracion_classcraft_habilitada`).
- `GET /admin/integraciones`, `PUT /admin/integraciones/{plataforma} {habilitada}`.
- Tokens de servicio: `POST /admin/integraciones/tokens {label, ttl_horas}` (muestra el token una sola vez), `GET /admin/integraciones/tokens`, `PATCH /admin/integraciones/tokens/{id} {revocado}` (la revocación es definitiva; `{"revocado": false}` devuelve 422).
- Webhooks (`X-Role-Token`): `POST /integraciones/kahoot/webhook`, `POST /integraciones/quizizz/webhook`, `POST /integraciones/classcraft/resultado`. Orden de validación: plataforma habilitada (403) → token válido (401) → payload y estudiante por `usuario`/`cedula` (422). Idempotencia vía `event_id` (`external_event_id = "<plataforma>:<event_id>"`; colisión con datos distintos = 409).
- **Alcance real**: son interfaces receptoras preparadas. La API real de resultados de Kahoot requiere plan Enterprise y consulta OAuth2 (sin webhook nativo); Quizizz y Classcraft también dependen del plan y requieren un conector intermedio.

### Juego en vivo
- `POST /juegos` (docente/admin): `{cuestionario_id, tiempo_por_pregunta (5..120, def. 20), permitir_invitados (def. false), curso_id?}` → `{pin, link}`. Congela un snapshot de las preguntas en `game_sessions`; con `curso_id` (propio y activo) restringe el ingreso a matriculados.
- `GET /juegos/{pin}` (público, con rate limit): `{existe, estado, jugadores_conectados, titulo, permitir_invitados, curso_nombre}`.
- `WS /ws/juegos/{pin}/host?token=<sesión>`: controla el flujo (`siguiente_pregunta`, `terminar`, eventos en tiempo real; ventana de gracia de 120 s ante caída del host).
- `WS /ws/juegos/{pin}/jugador`: primer mensaje `{apodo, token?, jugador_token?}`. Con `token` de estudiante identifica la cuenta; sin `token` solo entra si `permitir_invitados` está activo. Bloquea conexiones duplicadas por estudiante y permite reenganche.
- **Persistencia al terminar**: guarda `participaciones_juego` y `respuestas_juego` (incluyendo desconectados e invitados) e inyecta automáticamente un intento por cada estudiante identificado por el mismo pipeline de `/estudiante/intento` (`origen = "juego_en_vivo"`, `external_event_id = "juego:<pin>:<student_id>"`).

---

## Motor de diagnóstico pedagógico (`analytics.py` y `ai_engine.py`)

- **`analytics.py` (`StudentAnalytics`)**:
  - `analizar_tendencia`, `analizar_errores_detallado`, `detectar_patrones_error`.
  - `analizar_perfil_velocidad`: clasifica el ritmo del estudiante (`impulsivo`, `bloqueado`, `fluido`, `reflexivo`, `equilibrado`, `sin_datos`).
  - `analizar_dominio_temas` y `generar_plan_estudio`: calcula dominio por tema y genera acciones priorizadas.
  - `diagnosticar_estudiante`, `evaluar_riesgo_estudiante`, `analizar_curso` (incluye `grupos_refuerzo` y `recomendaciones_docente`) y `analizar_partida_pedagogica`.
  - Gamificación adaptativa: `calcular_puntos_adaptativos`, `evaluar_desbloqueos`, `obtener_recomendacion_nivel`.
- **`ai_engine.py`**:
  - Soporta modo determinista por reglas (por defecto, `AI_ENABLED=false`) y proveedores LLM configurables (`openai`, `anthropic`, `gemini`, `local_ollama`).
  - Aplica `DEFAULT_SYSTEM_PROMPT` o el prompt personalizado guardado en `AppConfig` (`ai_system_prompt`).
  - `generate_assistant_response`: genera respuestas contextuales para `estudiante`, `docente` y `admin` usando métricas reales de la sesión y la pantalla activa.

---

## Modelo de datos y migraciones (`models.py`)

- **Tablas (18 en total, creadas con `create_all`)**:
  - Progreso y gamificación: `student_profiles`, `attempt_history`, `achievements`, `daily_streaks`, `agent_messages`.
  - Cuentas y configuración: `account_users`, `user_sessions`, `integration_tokens`, `app_config`, `banned_nicknames`.
  - Organización académica: `periodos_academicos`, `cursos`, `matriculas`.
  - Cuestionarios y juego en vivo: `cuestionarios`, `preguntas_cuestionario`, `game_sessions`, `participaciones_juego`, `respuestas_juego`.
- **Migraciones idempotentes (`before_create` en `models.py`, escritas para SQLite y PostgreSQL)**:
  - `migrate_game_sessions`: agrega columnas de snapshot, tiempos, invitados y `curso_id`.
  - `migrate_account_users`: agrega `cedula`, `correo`, `debe_cambiar_password` y el índice único `ix_account_users_cedula`.
  - `migrate_attempt_history`: agrega `materia`, `external_event_id`, `feedback_json`, `origen` y su índice.
  - `migrate_cursos_periodo`: agrega `cursos.periodo_id` y el índice `ix_cursos_periodo_id`.
  - `migrate_agent_messages`: elimina la FK heredada de `agent_messages.student_id` → `student_profiles` (recreación segura en SQLite / `DROP CONSTRAINT` en PostgreSQL) para habilitar historial conversacional de docentes y administradores (`staff_{id}`).
- `student_profiles.device_key_hash` permanece en la BD sin uso por compatibilidad con bases existentes. Los PIN nunca se reutilizan.

---

## Frontend (`frontend/src`, React + Vite + Tailwind)

- **Sesión**: `{token, role, username, nombre, student_id, debe_cambiar_password}` en `localStorage.authSession`, validada contra `/auth/me` al cargar.
- **Proxy de desarrollo (`frontend/vite.config.js`)**: enruta `/auth`, `/estudiante`, `/docente`, `/periodos`, `/admin`, `/chatbot`, `/asistente`, `/juegos`, `/sistema`, `/integraciones`, `/api` y `/ws`.
- **Pantallas y componentes clave**:
  - **Acceso y contraseñas**: `Landing`, `AuthCard`, `PinJoin`, `PasswordForzada` / `PanelCambiarPassword` (`CambiarPassword.jsx`).
  - **Asistente contextual (`AsistenteDrawer.jsx`)**: panel lateral desplegable (compacto o ampliado) accesible desde `Sidebar.jsx` y botón flotante para los tres roles; muestra estado del motor IA y si hay prompt personalizado, sugerencias adaptadas a la pantalla actual, filtro por curso para docentes y reinicio de conversación (`DELETE /asistente/historial`) con validación de respuesta y manejo de error inline.
  - **Estudiante**: `ChatTab` (chat tutor dedicado), `EstudianteTab` + `ProgresoPanel` (con `GraficoEvolucion`, etiquetas de `origen` y diagnóstico pedagógico), `MisCursosTab`, `UnirseTab`, `JuegoJugador` (`/juego/<pin>`).
  - **Docente**:
    - `DocenteTab`: resumen del curso, alertas, grupos de refuerzo, filtro por curso (`CursoSelect.jsx`), inspección de progreso individual y restablecimiento de contraseña de estudiante.
    - `CursosTab`: filtros por período académico, creación/edición con selector de período y vista previa, archivado y restauración de cursos, gestión de matrícula y `CargaEstudiantes`.
    - `CuestionariosTab`: estudio de cuestionarios con barra de progreso de completitud, navegación rápida por pregunta, etiquetas de tema/materia, duración estimada, vista previa, duplicación y guarda contra cambios sin guardar.
    - `JuegoEnVivoTab`: consola de lanzamiento con búsqueda de cuestionarios, presets de tiempo por pregunta (15s–60s), resumen previo de sala y consola host en vivo.
    - `HistorialJuegosTab` (con filtro por curso, detalle por pregunta y exportación `.xlsx`) y `CargaMasivaTab`.
  - **Admin**: todas las vistas de docente + `AdminTab` con subsecciones de **Docentes**, **Períodos** (crear, editar, marcar vigente, cerrar/reabrir), **Motor IA y Prompt base del sistema** (editor con presets, límite de 4 000 caracteres y restauración por defecto), **Moderación de apodos** e **Integraciones** (`IntegracionesPanel`).

---

## Cómo ejecutar y verificar

```bash
# Backend: tests (SQLite en memoria, no toca students.db)
python -m pytest tests/ -q -p no:warnings   # 238 tests, 136 subtests

# Frontend: compilación de producción (genera frontend/dist)
cd frontend && npm install && npm run build

# Servidor (sirve API + frontend/dist)
uvicorn main:app --port 8000                # http://127.0.0.1:8000

# Desarrollo del frontend con recarga en vivo
# Backend en :8000 + `npm run dev` en frontend/ -> http://localhost:5173
```

Credenciales admin semilla por defecto: `admin` / `changeme123` (`ADMIN_SEED_USERNAME` / `ADMIN_SEED_PASSWORD`). Cambiarlas antes de cualquier demostración.

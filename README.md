# Agente Educativo Inteligente

Prototipo académico multi-rol de agente educativo para plataformas gamificadas. Combina análisis determinista del desempeño estudiantil, gestión de cursos y períodos académicos, cuestionarios con juego en vivo por WebSockets, carga masiva desde Excel/CSV y un asistente contextual configurable (motor de reglas por defecto o LLM opcional).

---

## Estado actual del prototipo

| Área | Estado |
|---|---|
| **Backend** | FastAPI + SQLAlchemy (SQLite por defecto; soporte configurado para PostgreSQL) |
| **Frontend** | SPA en React + Vite + Tailwind en `frontend/` (servido por FastAPI desde `frontend/dist`) |
| **Autenticación y roles** | `estudiante`, `docente` y `admin` con sesiones Bearer, cambio forzado de clave temporal, restablecimiento docente/admin y rate limiting en memoria |
| **Gestión académica** | Períodos académicos (vigencia y cierre), cursos con código de inscripción, archivado/restauración y carga masiva de estudiantes (cédula ecuatoriana validada) |
| **Gamificación y juego en vivo** | Estudio de cuestionarios, partidas en vivo por PIN y WebSockets, consola host, ranking, historial, análisis pedagógico y exportación a `.xlsx` |
| **Diagnóstico pedagógico** | Tendencias, errores detallados, perfil de velocidad, dominio por tema, plan de estudio priorizado, alertas y grupos de refuerzo |
| **Asistente contextual** | Panel lateral multi-rol (estudiante, docente y admin) con memoria conversacional y prompt base del sistema editable por el admin |
| **Integraciones externas** | Interfaces receptoras preparadas para Kahoot, Quizizz y Classcraft (apagadas por defecto, gobernadas por el admin con tokens revocables) |
| **Pruebas** | 238 tests de backend (+ 136 subtests) en verde y compilación de producción frontend en verde |

> Para el contrato detallado de cada endpoint ver `ESTADO_ACTUAL.md`. Para limitaciones arquitectónicas y pendientes previos a defensa ver `PENDIENTES.md`.

---

## Instalación y ejecución rápida

> Recomendado: Python 3.12 o superior y Node.js 18+.

### 1. Preparar entorno Python

```bash
python -m venv venv

# Windows PowerShell
.\venv\Scripts\Activate.ps1

# Linux / macOS
source venv/bin/activate

pip install -r requirements.txt
```

### 2. Compilar el frontend

```bash
cd frontend
npm install
npm run build
cd ..
```

### 3. Iniciar el servidor

```bash
uvicorn main:app --port 8000
```

Abrir `http://127.0.0.1:8000` (el backend sirve el frontend compilado en `frontend/dist`; `GET /api/info` muestra estado básico).

Para desarrollo del frontend con recarga rápida: mantener el backend en `:8000` y ejecutar `npm run dev` dentro de `frontend/` (`http://localhost:5173`).

### Base de datos

- **SQLite (por defecto)**: crea `students.db` automáticamente sin configuración adicional.
- **PostgreSQL (opcional)**: configurar en `.env`:
  ```env
  DB_TYPE=postgresql
  DB_USER=postgres
  DB_PASSWORD=tu_password
  DB_HOST=localhost
  DB_PORT=5432
  DB_NAME=agente_educativo
  ```
  > Nota: la batería de pruebas actual valida sobre SQLite; antes de usar PostgreSQL en producción conviene ejecutar una verificación dedicada.

### Credenciales iniciales de administración

Al arrancar por primera vez se crea un administrador semilla con `ADMIN_SEED_USERNAME` / `ADMIN_SEED_PASSWORD` (por defecto `admin` / `changeme123`). **Cambiar estas credenciales antes de cualquier demostración.**

---

## Flujo de uso por rol

1. **Estudiante**: se registra con nombre, usuario y contraseña (opcionalmente con código de curso) o ingresa con la clave temporal generada por carga masiva (con cambio obligatorio en el primer inicio). Registra intentos, consulta su progreso y gráfico de evolución, se une a cursos y partidas en vivo por PIN y utiliza el tutor/asistente contextual.
2. **Docente**: crea y administra cursos por período académico, matricula estudiantes por código o Excel/CSV, restablece contraseñas temporales, diseña cuestionarios (2 a 4 opciones, hasta 50 preguntas), lanza partidas en vivo, consulta el panel de alertas y grupos de refuerzo, revisa el historial de partidas (con exportación `.xlsx`), importa resultados masivos y usa el copiloto docente.
3. **Administrador**: accede a las funciones docentes en modo global, gestiona cuentas de docentes, administra períodos académicos (vigente/cerrado), configura el motor IA y el **prompt base del sistema**, modera apodos prohibidos y controla integraciones externas y tokens de servicio.

---

## API Endpoints

Todas las rutas protegidas utilizan `Authorization: Bearer <token>`. El detalle de payloads y códigos de respuesta está en `ESTADO_ACTUAL.md`.

| Área | Endpoints |
|---|---|
| **Sesión y seguridad** | `POST /auth/registro`, `POST /auth/login`, `POST /auth/logout`, `GET /auth/me`, `POST /auth/cambiar-password` |
| **Estudiante** | `POST /estudiante/inicio`, `POST /estudiante/intento`, `GET /estudiante/historial`, `GET /estudiante/estadisticas`, `POST /chatbot/mensaje`, `POST /estudiante/cursos/unirse`, `GET /estudiante/cursos` |
| **Asistente multi-rol** | `POST /asistente/mensaje`, `DELETE /asistente/historial` |
| **Períodos académicos** | `GET /periodos`, `GET/POST /admin/periodos`, `PUT /admin/periodos/{id}`, `POST /admin/periodos/{id}/vigente`, `POST /admin/periodos/{id}/cerrar`, `POST /admin/periodos/{id}/reabrir` |
| **Docente y analítica** | `GET /docente/estudiantes`, `POST /docente/estudiantes/{student_id}/reset-password`, `GET /docente/resumen-curso`, `GET /docente/alertas`, `GET /docente/carga-masiva/plantilla`, `POST /docente/carga-masiva` |
| **Cursos y matrícula** | `GET/POST /docente/cursos`, `GET/PUT/DELETE /docente/cursos/{id}`, `POST /docente/cursos/{id}/restaurar`, `POST /docente/cursos/{id}/regenerar-codigo`, `GET /docente/cursos/{id}/estudiantes`, `DELETE /docente/cursos/{id}/estudiantes/{student_id}`, `GET /docente/cursos/{id}/estudiantes/plantilla`, `POST /docente/cursos/{id}/estudiantes/carga`, `GET /docente/cargas-estudiantes/{id}/credenciales` |
| **Cuestionarios** | `GET/POST /docente/cuestionarios`, `GET/PUT/DELETE /docente/cuestionarios/{id}`, `POST /docente/cuestionarios/{id}/duplicar` |
| **Juego en vivo** | `POST /juegos`, `GET /juegos/{pin}`, `WS /ws/juegos/{pin}/host`, `WS /ws/juegos/{pin}/jugador` |
| **Historial de partidas** | `GET /docente/juegos`, `GET /docente/juegos/{pin}`, `GET /docente/juegos/{pin}/exportar` |
| **Administración** | `GET/POST /admin/docentes`, `PATCH /admin/docentes/{id}`, `GET/PUT /admin/config/llm`, `GET/POST/DELETE /admin/palabras-prohibidas`, `GET /admin/integraciones`, `PUT /admin/integraciones/{plataforma}`, `GET/POST /admin/integraciones/tokens`, `PATCH /admin/integraciones/tokens/{id}` |
| **Integraciones** | `POST /integraciones/kahoot/webhook`, `POST /integraciones/quizizz/webhook`, `POST /integraciones/classcraft/resultado` (`X-Role-Token`) |
| **Sistema** | `GET /sistema/ia`, `GET /api/info` |

---

## Carga masiva (Excel / CSV)

### Carga de resultados (`POST /docente/carga-masiva`)
- Plantilla en `GET /docente/carga-masiva/plantilla` (hojas «Resultados» e «Instrucciones»).
- Columnas: `usuario, cedula, materia, tema, puntaje, tiempo_respuesta, errores, fecha` (basta con `usuario` o `cedula`; máx. 5 MB / 2 000 filas). Con `?curso_id=` solo se aceptan estudiantes matriculados en ese curso.

### Carga de estudiantes por curso (`POST /docente/cursos/{id}/estudiantes/carga`)
- Plantilla en `GET /docente/cursos/{id}/estudiantes/plantilla` (máx. 500 filas / 2 MB).
- Columnas:

| Columna | Obligatoria | Formato |
|---|---|---|
| `cedula` | Sí | Cédula ecuatoriana válida de 10 dígitos (provincia 01-24 o 30, dígito verificador módulo 10) |
| `nombres` | Sí | Texto, máx. 60 caracteres |
| `apellidos` | Sí | Texto, máx. 60 caracteres |
| `correo` | No | Correo con formato válido |
| `usuario` | No | 3-30 caracteres `[a-z0-9._-]`; si falta o está ocupado se genera automáticamente |

Las cuentas nuevas reciben una contraseña temporal descargable **una sola vez** (`credenciales_id`, vigencia de 30 minutos) y deben cambiarla al iniciar sesión.

---

## Configuración de IA y prompt del sistema

El motor (`ai_engine.py`) puede configurarse desde `.env` o en caliente desde **Administración → Motor IA** (`GET/PUT /admin/config/llm`), incluyendo un **prompt base del sistema** editable (`ai_system_prompt`, con restauración al valor por defecto).

1. **Modo determinista sin IA (por defecto)**: `AI_ENABLED=false`. Usa análisis estadístico, diagnóstico pedagógico y reglas contextuales sin costos externos.
2. **IA local (Ollama)**: `AI_ENABLED=true`, `AI_PROVIDER=local_ollama`, modelo local (p. ej. `mistral`).
3. **IA en la nube**: `AI_ENABLED=true`, `AI_PROVIDER=openai | anthropic | gemini` con su respectiva clave API y modelo.

Para análisis comparativo académico ver `PROPUESTA_ACADEMICA_IA.md` y `OPCIONES_SIN_IA.md`.

---

## Motor pedagógico y gamificación (`analytics.py`)

- **Diagnóstico estudiantil**: tendencia de los últimos intentos (`mejorando`, `estable`, `bajando`), dominio por tema, análisis detallado de errores, perfil de velocidad (`impulsivo`, `bloqueado`, `fluido`, `reflexivo`, `equilibrado`) y plan de estudio priorizado.
- **Diagnóstico de curso y partida**: evaluación de riesgo estudiantil, grupos de refuerzo sugeridos, recomendaciones docentes y análisis pedagógico por pregunta en partidas finalizadas.
- **Gamificación adaptativa**: cálculo de puntos con bonificaciones por mejora, rapidez y racha diaria; insignias automáticas (puntuación perfecta, rachas de 3 y 7 días, mejora significativa, consistencia) y recomendación de nivel (`bajar`, `mantener`, `subir`).

---

## Estructura de la base de datos (`models.py`)

18 tablas gestionadas con SQLAlchemy y migraciones idempotentes al arranque:

- **Progreso y agente**: `student_profiles`, `attempt_history`, `achievements`, `daily_streaks`, `agent_messages`.
- **Cuentas y configuración**: `account_users`, `user_sessions`, `integration_tokens`, `app_config`, `banned_nicknames`.
- **Organización académica**: `periodos_academicos`, `cursos`, `matriculas`.
- **Cuestionarios y juego en vivo**: `cuestionarios`, `preguntas_cuestionario`, `game_sessions`, `participaciones_juego`, `respuestas_juego`.

---

## Pruebas

```bash
# Suite completa de backend (SQLite en memoria, no modifica students.db)
python -m pytest tests/ -q -p no:warnings

# Verificación de compilación de producción del frontend
cd frontend && npm run build
```

---

## Estructura del proyecto

```text
Prototipo-Agente-Educativo/
├── main.py                      # API FastAPI, WebSockets, rate limiting y servicio del SPA
├── database.py                  # Configuración de conexión SQLite / PostgreSQL
├── models.py                    # 18 modelos SQLAlchemy + migraciones idempotentes
├── schemas.py                   # Esquemas Pydantic de entrada/salida
├── auth.py                      # Sesiones Bearer, hash PBKDF2, RBAC y semilla admin
├── periodos.py                  # Lógica de períodos académicos y semilla inicial
├── cursos.py                    # Cursos, códigos de inscripción y matrículas
├── cuestionarios.py             # Validación, CRUD auxiliar y cuestionario de ejemplo
├── estudiantes_carga.py         # Carga masiva de estudiantes (cédula EC y credenciales)
├── integraciones.py             # Control de integraciones externas y tokens de servicio
├── analytics.py                 # Motor determinista de diagnóstico pedagógico y gamificación
├── ai_engine.py                 # Motor de feedback/asistente (reglas + LLM + system prompt)
├── generar_plantilla.py         # Generador auxiliar de plantilla de resultados
├── frontend/                    # SPA React + Vite + Tailwind (componentes y build dist/)
├── tests/                       # Suite pytest (238 tests, 136 subtests)
├── ESTADO_ACTUAL.md             # Contrato técnico vigente de la API y del frontend
├── PENDIENTES.md                # Pendientes priorizados y limitaciones de arquitectura
├── RESUMEN_EJECUTIVO.md         # Síntesis ejecutiva para seguimiento y defensa
├── PROPUESTA_ACADEMICA_IA.md    # Comparativa académica de estrategias de IA
├── OPCIONES_SIN_IA.md           # Análisis del enfoque determinista sin LLM
└── requirements.txt             # Dependencias Python
```

---

## Troubleshooting

- **`ModuleNotFoundError`**: activar el entorno virtual y ejecutar `pip install -r requirements.txt`.
- **Error de CORS**: el backend exige orígenes explícitos en `CORS_ORIGINS` (por defecto `http://localhost:5500,http://127.0.0.1:5500,http://localhost:5173,http://127.0.0.1:5173`; rechaza `*` y `null`). Si el frontend corre en otro origen, agregarlo a `CORS_ORIGINS` en `.env`.
- **`429 Demasiadas solicitudes`**: está activo `InMemoryRateLimiter`. Esperar el tiempo indicado en `Retry-After` o definir `RATE_LIMIT_ENABLED=false` únicamente en pruebas locales controladas.
- **Cambios en frontend no visibles en `:8000`**: recompilar con `cd frontend && npm run build`, o trabajar contra `npm run dev` en `http://localhost:5173`.
- **Base de datos no se crea**: verificar permisos de escritura en la carpeta del proyecto (SQLite) o que el servicio PostgreSQL esté activo.

---

## Referencias académicas

- **Gamificación**: Baldrich et al. (2024), Simsek (2024)
- **Aprendizaje adaptativo**: Coursera Staff (2025)
- **Agentes IA**: Limited (2025), Anglen (2024)

## Autor

**Cedeño Parrales Ambar Samantha**  
Trabajo de Titulación — Ingeniería en Tecnología de la Información  
Universidad Laica "Eloy Alfaro" de Manabí

## Licencia

Proyecto académico. Uso libre para fines educativos.

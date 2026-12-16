# Agente Educativo Inteligente

Prototipo funcional multi-rol desarrollado para validar el trabajo de titulación **«Modelo Metodológico para la Integración de Agentes Inteligentes en Plataformas Gamificadas Educativas»**. Combina diagnóstico pedagógico determinista, gestión académica por períodos y cursos, cuestionarios con juego en vivo por PIN y WebSockets, carga masiva desde Excel/CSV y un asistente contextual configurable (motor de reglas por defecto o LLM opcional).

| Necesito… | Camino directo |
|---|---|
| Ejecutarlo en Windows con 1 clic | Doble clic en `iniciar.bat` (y `cargar_datos_prueba.bat` para datos demo) |
| Desplegarlo con Docker (SQLite) | `docker compose up --build` → `http://localhost:8000` |
| Desplegarlo con Docker + PostgreSQL | `docker compose --profile postgres up --build app-postgres` → `http://localhost:8000` |
| Correr las pruebas y verificar el build | `python -m pytest tests/ -q -p no:warnings` y `cd frontend && npm run build` |

---

## Inicio rápido

### Opción A — Windows en 1 clic (recomendada para demostraciones locales)

**Requisitos previos**: Python 3.12+ (con *Add python.exe to PATH*) y Node.js 18+/20+ LTS.

1. **(Opcional) Cargar datos de demostración**: ejecuta `cargar_datos_prueba.bat` y confirma con `S`. Reinicia `students.db` con períodos, cursos, 4 docentes, 30 estudiantes, cuestionarios, partidas finalizadas y los 4 archivos de prueba en `datos_prueba/`.
2. **Iniciar la aplicación**: haz doble clic en `iniciar.bat`. El script verifica Python y Node.js, crea `.env` desde `.env.example` si no existe, prepara el entorno virtual, instala dependencias de backend y frontend, levanta ambos servicios en ventanas separadas y abre el navegador automáticamente.
3. **Accesos locales**:
   - Interfaz web (Vite): `http://localhost:5173`
   - Documentación interactiva API (Swagger): `http://127.0.0.1:8000/docs`
   - Estado del servidor: `http://127.0.0.1:8000/api/info`
4. **Detener**: cierra las dos ventanas abiertas (*Backend (8000)* y *Frontend (5173)*).

> Si necesitas volver a ejecutar `cargar_datos_prueba.bat`, cierra primero la ventana del Backend para evitar bloqueos sobre `students.db`.

---

### Opción B — Despliegue con Docker

La imagen `Dockerfile` es multi-etapa (compila el SPA en Node 20 y lo sirve junto con la API FastAPI y WebSockets desde Python 3.12 como usuario no privilegiado `appuser`, con `HEALTHCHECK` sobre `/api/info`).

#### Modo SQLite persistente (por defecto)

```bash
docker compose up --build
```

- Crea un volumen persistente (`sqlite_data`) montado en `/app/data` (donde se almacena `students.db`).
- Abre `http://localhost:8000` (puerto configurable con `APP_PORT`).

#### Modo PostgreSQL (perfil opcional)

```bash
docker compose --profile postgres up --build app-postgres
```

- Levanta automáticamente `postgres:16-alpine` (con volumen `postgres_data` y `pg_isready`) y el contenedor `app-postgres` en `http://localhost:8000` sin entrar en conflicto de puerto con el servicio SQLite por defecto.
- Para detener y conservar datos: `docker compose --profile postgres down`.

---

### Opción C — Instalación manual (Windows / Linux / macOS)

```bash
# 1. Crear y activar entorno virtual Python
python -m venv venv
# Windows PowerShell:
.\venv\Scripts\Activate.ps1
# Linux / macOS:
# source venv/bin/activate

# 2. Instalar dependencias del backend y copiar variables de entorno
pip install -r requirements.txt
cp .env.example .env

# 3. Compilar el frontend para producción
cd frontend
npm install
npm run build
cd ..

# 4. Iniciar el servidor (sirve API, WebSockets y frontend/dist en :8000)
uvicorn main:app --host 127.0.0.1 --port 8000
```

- **Modo producción local**: abrir `http://127.0.0.1:8000`.
- **Modo desarrollo con recarga rápida**: mantener `uvicorn main:app --reload --port 8000` y ejecutar `npm run dev` dentro de `frontend/` (`http://localhost:5173`; Vite redirige automáticamente las rutas de API y WebSockets a `:8000`).

---

## Credenciales de demostración y archivos de prueba

> **Advertencia de seguridad**: al primer arranque se crea un administrador semilla con `ADMIN_SEED_USERNAME` / `ADMIN_SEED_PASSWORD` (`admin` / `changeme123` por defecto). **Cambia estas credenciales en `.env` o desde la interfaz antes de cualquier demostración pública o despliegue.**

Tras ejecutar `cargar_datos_prueba.bat` (o `python generar_datos_prueba.py`) quedan disponibles las siguientes cuentas:

| Rol | Usuario(s) | Contraseña | Alcance demo |
|---|---|---|---|
| **Administrador** | `admin` | `changeme123` *(o valor de `.env`)* | Gestión global, períodos, docentes, Motor IA y prompt, integraciones |
| **Docente** | `prof.ramirez`, `prof.salazar`, `prof.mendoza`, `prof.ortega` | `Docente2026*` | Matemáticas, Ciencias Naturales, Lengua y Literatura, Programación |
| **Estudiante** | `sofia.vargas`, `mateo.paredes`, `camila.torres`, `diego.zambrano`, `valentina.cevallos` *(30 cuentas en total)* | `Estud2026*` | Perfiles variados (fluido, mejora fuerte, reflexivo, impulsivo, bloqueado) |

### Archivos listos para probar cargas masivas (`datos_prueba/`)

| Archivo | Uso en la interfaz | Contenido |
|---|---|---|
| `datos_prueba/importar_estudiantes_nuevos.xlsx` | **Cursos → Carga masiva de estudiantes** | 8 estudiantes nuevos (cédulas ecuatorianas válidas) + 1 ya existente de otro curso |
| `datos_prueba/importar_estudiantes_nuevos.csv` | **Cursos → Carga masiva de estudiantes** | 5 estudiantes nuevos adicionales en formato CSV |
| `datos_prueba/importar_notas_matematicas_10A.xlsx` | **Carga masiva de resultados** | Resultados de evaluación para Matemáticas 10.º A |
| `datos_prueba/importar_notas_ciencias_9B.csv` | **Carga masiva de resultados** | Resultados de evaluación para Ciencias Naturales 9.º B |

---

## Variables de entorno (`.env.example`)

El archivo `.env.example` documenta todas las variables soportadas por el backend:

| Grupo | Variables | Valor por defecto / Notas |
|---|---|---|
| **Base de datos** | `DB_TYPE`, `SQLITE_PATH` | `sqlite`, `./students.db` (en Docker: `/app/data/students.db`) |
| **PostgreSQL** | `DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASSWORD`, `DB_NAME` | `localhost`, `5432`, `postgres`, `password`, `agente_educativo` |
| **Admin inicial** | `ADMIN_SEED_USERNAME`, `ADMIN_SEED_PASSWORD` | `admin`, `changeme123` (solo se aplica si no existe ningún admin) |
| **Red y seguridad** | `CORS_ORIGINS`, `RATE_LIMIT_ENABLED` | Orígenes explícitos (rechaza `*` y `null`); rate limit activo (`true`) |
| **Motor IA** | `AI_ENABLED`, `AI_PROVIDER`, `AI_MODEL`, `AI_SYSTEM_PROMPT` | `false` (motor determinista), `openai`, `gpt-4o-mini` |
| **Credenciales LLM** | `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `GEMINI_API_KEY`, `OLLAMA_BASE_URL`, `AI_BASE_URL`, `AI_API_KEY` | Vacías por defecto (`OLLAMA_BASE_URL=http://127.0.0.1:11434`); también editables en caliente en **Administración → Motor IA** |

---

## Funcionalidades clave

### Matriz por rol

| Rol | Capacidades principales |
|---|---|
| **Estudiante** | Registro propio o ingreso con clave temporal (cambio obligatorio en el primer inicio); inscripción a cursos por código; registro de intentos; panel de progreso con gráfico de evolución, insignias, rachas y plan de estudio priorizado; unión a partidas en vivo por PIN; asistente tutor contextual. |
| **Docente** | Gestión de cursos por período académico (código de inscripción, archivado/restauración); matrícula individual o masiva por Excel/CSV (validación de cédula ecuatoriana módulo 10 y descarga única de credenciales temporales); restablecimiento de contraseñas; creación y gestión de cuestionarios (2 a 4 opciones, hasta 50 preguntas) con **confirmación mediante contraseña** para acciones sensibles (`POST /auth/verificar-password`); consola de juego en vivo por PIN/WebSockets; historial de partidas con análisis por pregunta y exportación `.xlsx`; tablero de alertas y grupos de refuerzo; carga masiva de resultados; copiloto docente contextual. |
| **Administrador** | Acceso docente en modo global; gestión de cuentas de docentes; administración de períodos académicos (crear, marcar vigente, cerrar y reabrir); configuración en caliente del **Motor IA** y del **prompt base del sistema** (con restauración al valor por defecto); moderación de apodos prohibidos; gobierno de integraciones externas y tokens de servicio revocables. |

### Motor pedagógico determinista e IA configurable

1. **Analítica determinista (`analytics.py`)**: calcula tendencias recientes (`mejorando`, `estable`, `bajando`), dominio por tema, análisis de errores frecuentes, perfil de velocidad de respuesta (`impulsivo`, `bloqueado`, `fluido`, `reflexivo`, `equilibrado`), plan de estudio priorizado, nivel de riesgo, grupos de refuerzo y gamificación adaptativa (puntos con bonificaciones, rachas diarias, insignias y recomendación de dificultad).
2. **Motor de respuestas y asistente contextual (`ai_engine.py`)**: panel lateral disponible para los tres roles con memoria conversacional por usuario, conciencia de la pantalla/curso actual y tres modos de operación:
   - **Reglas deterministas (por defecto, `AI_ENABLED=false`)**: costo cero, 100 % reproducible y auditable.
   - **LLM local (`local_ollama`)**: ejecución privada sin dependencia de nube (ej. `llama3.2`, `mistral`).
   - **LLM en la nube / compatible**: `openai`, `anthropic`, `gemini` u `openai_compatible` (Groq, OpenRouter, vLLM, etc.), regido por el **system prompt editable** desde administración.

### Juego en vivo e integraciones preparadas

- **Juego en vivo por PIN y WebSockets**: el docente lanza una partida desde cualquier cuestionario, controla el avance desde la consola host y al finalizar los resultados de los estudiantes identificados se registran automáticamente en el historial analítico y quedan disponibles para exportación a `.xlsx`.
- **Integraciones externas preparadas**: endpoints dedicados para Kahoot (`/integraciones/kahoot/webhook`), Quizizz (`/integraciones/quizizz/webhook`) y Classcraft (`/integraciones/classcraft/resultado`), apagados por defecto y autenticados mediante `X-Role-Token` administrados por el rol `admin`.

---

## Arquitectura general

```mermaid
flowchart TD
    UI["SPA React + Vite + Tailwind (frontend/)"]
    API["FastAPI Backend (main.py) - REST Bearer & WebSockets"]
    RBAC["Autenticación, RBAC y Rate Limiter (auth.py)"]
    ACAD["Períodos, Cursos, Cuestionarios y Cargas Excel/CSV"]
    GAME["Juego en vivo por PIN (WebSockets en memoria)"]
    INT["Integraciones receptoras (Kahoot, Quizizz, Classcraft)"]
    PED["Motor Pedagógico y Gamificación (analytics.py)"]
    AI["Motor de Respuestas y Asistente (ai_engine.py: Reglas / LLM)"]
    DB[("SQLAlchemy - 18 tablas (SQLite / PostgreSQL)")]

    UI --> API
    API --> RBAC
    API --> ACAD
    API --> GAME
    API --> INT
    ACAD --> PED
    GAME --> PED
    INT --> PED
    PED --> DB
    PED --> AI
    AI --> DB
```

### Estructura del repositorio

```text
Prototipo-Agente-Educativo/
├── iniciar.bat                      # Arranque 1 clic en Windows (Backend + Frontend + navegador)
├── cargar_datos_prueba.bat          # Reinicia students.db con dataset demo y archivos de prueba
├── Dockerfile                       # Imagen multi-etapa (Node 20 build + Python 3.12 runtime)
├── docker-compose.yml               # Despliegue SQLite por defecto + perfil opcional PostgreSQL
├── .env.example                     # Plantilla documentada de variables de entorno
├── main.py                          # API FastAPI, WebSockets, rate limiting y servicio del SPA
├── database.py                      # Conexión SQLite (con SQLITE_PATH) / PostgreSQL
├── models.py                        # 18 modelos SQLAlchemy y migraciones idempotentes
├── schemas.py                       # Esquemas Pydantic de entrada/salida
├── auth.py                          # Sesiones Bearer, hash PBKDF2, RBAC y semilla admin
├── periodos.py                      # Gestión de períodos académicos y vigencia
├── cursos.py                        # Cursos, códigos de inscripción y matrículas
├── cuestionarios.py                 # Validación de cuestionarios y semilla de ejemplo
├── estudiantes_carga.py             # Carga masiva de estudiantes (cédula EC y credenciales)
├── integraciones.py                 # Control de integraciones externas y tokens revocables
├── analytics.py                     # Motor determinista de diagnóstico pedagógico y gamificación
├── ai_engine.py                     # Motor de feedback y asistente (reglas + LLM + system prompt)
├── generar_datos_prueba.py          # Semilla reproducible del dataset de demostración
├── generar_plantilla.py             # Generador de plantilla Excel de resultados
├── plantilla_carga_resultados.xlsx  # Plantilla servida por /docente/carga-masiva/plantilla
├── datos_prueba/                    # 4 archivos CSV/XLSX listos para pruebas de carga masiva
├── frontend/                        # SPA React + Vite + Tailwind
├── tests/                           # Suite automatizada pytest (SQLite en memoria)
└── requirements.txt                 # Dependencias Python fijadas
```

### Principales grupos de endpoints

Todas las rutas protegidas requieren `Authorization: Bearer <token>`. El detalle interactivo de esquemas y códigos HTTP se consulta en `GET /docs`.

| Área | Rutas principales |
|---|---|
| **Sesión y seguridad** | `POST /auth/registro`, `POST /auth/login`, `POST /auth/logout`, `GET /auth/me`, `POST /auth/cambiar-password`, `POST /auth/verificar-password` |
| **Estudiante** | `POST /estudiante/inicio`, `POST /estudiante/intento`, `GET /estudiante/historial`, `GET /estudiante/estadisticas`, `POST /estudiante/cursos/unirse`, `GET /estudiante/cursos` |
| **Asistente contextual** | `POST /asistente/mensaje`, `DELETE /asistente/historial`, `POST /chatbot/mensaje` |
| **Períodos académicos** | `GET /periodos`, `GET/POST /admin/periodos`, `PUT /admin/periodos/{id}`, `POST /admin/periodos/{id}/vigente`, `POST /admin/periodos/{id}/cerrar`, `POST /admin/periodos/{id}/reabrir` |
| **Docente y analítica** | `GET /docente/estudiantes`, `POST /docente/estudiantes/{student_id}/reset-password`, `GET /docente/resumen-curso`, `GET /docente/alertas`, `GET /docente/carga-masiva/plantilla`, `POST /docente/carga-masiva` |
| **Cursos y matrícula** | `GET/POST /docente/cursos`, `GET/PUT/DELETE /docente/cursos/{id}`, `POST /docente/cursos/{id}/restaurar`, `POST /docente/cursos/{id}/regenerar-codigo`, `GET /docente/cursos/{id}/estudiantes`, `DELETE /docente/cursos/{id}/estudiantes/{student_id}`, `GET /docente/cursos/{id}/estudiantes/plantilla`, `POST /docente/cursos/{id}/estudiantes/carga`, `GET /docente/cargas-estudiantes/{id}/credenciales` |
| **Cuestionarios** | `GET/POST /docente/cuestionarios`, `GET/PUT/DELETE /docente/cuestionarios/{id}`, `POST /docente/cuestionarios/{id}/duplicar` |
| **Juego en vivo e historial** | `POST /juegos`, `GET /juegos/{pin}`, `WS /ws/juegos/{pin}/host`, `WS /ws/juegos/{pin}/jugador`, `GET /docente/juegos`, `GET /docente/juegos/{pin}`, `GET /docente/juegos/{pin}/exportar` |
| **Administración** | `GET/POST /admin/docentes`, `PATCH /admin/docentes/{id}`, `GET/PUT /admin/config/llm`, `GET/POST/DELETE /admin/palabras-prohibidas`, `GET /admin/integraciones`, `PUT /admin/integraciones/{plataforma}`, `GET/POST /admin/integraciones/tokens`, `PATCH /admin/integraciones/tokens/{id}` |
| **Integraciones externas** | `POST /integraciones/kahoot/webhook`, `POST /integraciones/quizizz/webhook`, `POST /integraciones/classcraft/resultado` (`X-Role-Token`) |
| **Sistema** | `GET /api/info`, `GET /sistema/ia` |

---

## Alcance y limitaciones conocidas del prototipo

Estas decisiones delimitan el alcance del prototipo académico y orientan líneas de evolución futura hacia producción:

| Dimensión | Limitación actual | Evolución recomendada |
|---|---|---|
| **Estado en memoria (1 proceso / 1 worker)** | Las salas activas de juego en vivo (WebSockets), el rate limiter (`InMemoryRateLimiter`) y los enlaces de descarga única de credenciales temporales (vigencia 30 min) residen en memoria de un solo proceso. Un reinicio pierde partidas activas o enlaces pendientes. | Incorporar un broker compartido (ej. Redis pub/sub y almacenamiento temporal) para soportar múltiples workers. |
| **Integraciones externas preparadas** | Kahoot, Quizizz y Classcraft están implementadas como interfaces receptoras apagadas por defecto. Conectar cuentas reales requiere licencias institucionales (ej. API de resultados de Kahoot requiere plan Enterprise + OAuth2) y un servicio conector intermedio que reenvíe eventos con `X-Role-Token`. | Desarrollar conectores/webhooks intermedios específicos según las licencias de la institución. |
| **Base de datos validada** | Los modelos y migraciones contemplan SQLite y PostgreSQL (incluido perfil en `docker-compose.yml`), pero la suite automatizada de pruebas se ejecuta sobre SQLite. | Ejecutar una batería de integración dedicada contra PostgreSQL antes de despliegue productivo. |
| **Seguridad de prototipo** | Los tokens de sesión se almacenan en `localStorage` y no existe envío de correo autoservicio para recuperación de claves (el restablecimiento lo realiza docente/admin). | Migrar a cookies `HttpOnly` + `SameSite` + protección CSRF e integrar servicio SMTP. |
| **Cuestionarios y cobertura UI** | Solo preguntas de opción múltiple (2 a 4 opciones) sin imágenes; la suite automatizada cubre el backend y la compilación frontend (sin tests E2E de navegador). | Añadir tipos de pregunta adicionales y pruebas UI con Vitest / Playwright. |

---

## Pruebas automatizadas y compilación

```bash
# Suite completa de backend (SQLite en memoria; no modifica students.db)
.\venv\Scripts\python.exe -m pytest tests/ -q -p no:warnings

# Compilación de producción del frontend
cd frontend
npm run build
```

- **Backend**: 243 pruebas automatizadas en `tests/` (cubre autenticación, seguridad, hardening, períodos, cursos, carga Excel/CSV, cuestionarios, juego en vivo, motor pedagógico, configuración LLM, asistente contextual y resolución de `SQLITE_PATH`).
- **Frontend**: `npm run build` genera el bundle de producción en `frontend/dist/`.

---

## Solución de problemas frecuentes

| Síntoma | Causa habitual y solución |
|---|---|
| `ModuleNotFoundError` al ejecutar Python | Activa el entorno virtual (`.\venv\Scripts\Activate.ps1`) y ejecuta `pip install -r requirements.txt`. |
| Error de CORS en el navegador | El backend exige orígenes explícitos en `CORS_ORIGINS` (rechaza `*` y `null`). Agrega la URL del frontend en `.env`. |
| `429 Demasiadas solicitudes` | El rate limiter en memoria protegió el endpoint. Espera el tiempo de `Retry-After` o define `RATE_LIMIT_ENABLED=false` solo en pruebas locales. |
| `students.db` bloqueada al correr `cargar_datos_prueba.bat` | Cierra primero la ventana del Backend (o detén `uvicorn`) y vuelve a ejecutar el script. |
| Cambios en `frontend/` no aparecen en `:8000` | Recompila con `cd frontend && npm run build`, o trabaja en modo desarrollo en `http://localhost:5173`. |

---

## Referencias académicas y autoría

- **Gamificación**: Baldrich et al. (2024), Simsek (2024)
- **Aprendizaje adaptativo**: Coursera Staff (2025)
- **Agentes IA**: Limited (2025), Anglen (2024)

**Autora**: Cedeño Parrales Ambar Samantha  
**Trabajo de Titulación**: Ingeniería en Tecnología de la Información — Universidad Laica «Eloy Alfaro» de Manabí  
**Licencia**: Proyecto académico de uso libre para fines educativos.

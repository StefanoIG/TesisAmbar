# 🤖 Agente Educativo Inteligente - Fase 1

Agente IA para plataformas gamificadas educativas. Prototipo académico con análisis inteligente del desempeño estudiantil.

## 📋 Estado Actual

**Fase 1 Completa**: Base de datos + Análisis + Lógica adaptativa
**Fase 2 Completa**: Integración IA opcional + Endpoints de plataformas

### ✅ Implementado:
- ✓ SQLite + PostgreSQL support (configurable)
- ✓ Análisis inteligente sin IA (tendencias, patrones de error), puntos adaptativos, racha diaria, insignias, niveles
- ✓ Integración opcional de IA (OpenAI/Claude/Gemini/Ollama) para feedback y chat
- ✓ **Cuentas de estudiante** (registro + login; el progreso queda ligado a la cuenta)
- ✓ **Cuestionarios** creados por el docente (con uno de ejemplo) y **juego en vivo** propio (PIN, WebSockets)
- ✓ Al terminar una partida, el resultado de cada estudiante identificado se carga solo al análisis adaptativo
- ✓ Historial de partidas con ranking, estadística por pregunta y exportación a Excel
- ✓ Carga masiva de resultados desde Excel/CSV (docente)
- ✓ Cursos con código de inscripción; matrícula por código, al registrarse o por carga masiva de estudiantes (Excel/CSV, cédula ecuatoriana validada)
- ✓ Partidas en vivo por curso (solo matriculados) y filtros por curso en panel, alertas e historial
- ✓ Integraciones con Kahoot/Quizizz/Classcraft restauradas, apagadas por defecto y controladas por el admin
- ✓ Roles: estudiante, docente, admin

### 📅 Próximas Fases:
- [ ] Panel docente con más visualizaciones
- [ ] Desafíos personalizados

### ⚙️ Opciones de IA:
**Lee `PROPUESTA_ACADEMICA_IA.md` para elegir tu estrategia:**
- **Opción 1 (Recomendado)**: Sin IA integrada - Análisis puro
- **Opción 2**: IA Local Gratuita (Ollama) - LLM local sin costos
- **Opción 3**: IA Cloud (OpenAI/Claude/Gemini) - Máxima calidad, costo variable

---

## 🚀 Instalación

> Recomendado: Python 3.12 o superior. Estas dependencias están ajustadas para instalarse sin compilar extensiones nativas en Windows con Python 3.13.

### 1. Clonar y entrar al directorio
```bash
cd c:\chatbot_educativo
```

### 2. Instalar dependencias
```bash
pip install -r requirements.txt
```

### 3. Elegir Base de Datos

#### Opción A: SQLite (recomendado para prototipo)
```bash
# Ya está configurado por defecto en .env
# No necesita configuración extra
```

#### Opción B: PostgreSQL
```bash
# Si tienes PostgreSQL instalado localmente:
# Editar .env:
DB_TYPE=postgresql
DB_USER=postgres
DB_PASSWORD=tu_password
DB_HOST=localhost
DB_PORT=5432
DB_NAME=agente_educativo

# O usando Docker:
docker run --name postgres_chatbot \
  -e POSTGRES_USER=postgres \
  -e POSTGRES_PASSWORD=password \
  -e POSTGRES_DB=agente_educativo \
  -p 5432:5432 \
  -d postgres:15
```

### 4. Activar entorno virtual
```bash
# Windows PowerShell
.\venv\Scripts\Activate.ps1

# O
python -m venv venv
.\venv\Scripts\activate
```

### 5. Iniciar servidor
```bash
uvicorn main:app --reload
```

✓ Servidor corriendo en: `http://127.0.0.1:8000`

---

## 📖 Uso

### Abrir aplicación
```
Compilar el frontend una vez (`cd frontend && npm install && npm run build`) y abrir
http://127.0.0.1:8000 (el backend sirve la app). Para desarrollo: `npm run dev` en `frontend/`
y abrir http://localhost:5173.
```

### Flujo de uso

1. **Estudiante**: se registra (nombre, usuario, contraseña) o inicia sesión; el perfil se crea y enlaza solo
   (`student_id` = `est-<usuario>`). Registra intentos, chatea con el agente, ve su progreso y se une a partidas en vivo.
   Con el código de un curso (al registrarse o en "unirse") queda matriculado. Si el docente lo cargó por Excel, entra con una
   contraseña temporal y debe cambiarla en su primer inicio de sesión.
2. **Docente**: crea cursos y comparte su código (o sube la lista de estudiantes en Excel), crea cuestionarios (2 a 4 opciones
   por pregunta, hasta 50 preguntas), crea una partida con el PIN (opcionalmente solo para un curso), revisa el historial y
   exporta resultados. También puede subir un Excel con resultados.
3. **Admin**: además crea cuentas de docente, configura la IA y modera apodos del juego.

Rol por defecto del admin semilla: `admin` / `changeme123` (variables `ADMIN_SEED_USERNAME` / `ADMIN_SEED_PASSWORD`).

---

## 🔌 API Endpoints

Todas las rutas protegidas usan `Authorization: Bearer <token>`; el token se obtiene en `POST /auth/login`
o `POST /auth/registro` (devuelven `{token, role, username, nombre?, student_id?, debe_cambiar_password}`). Detalle completo en `ESTADO_ACTUAL.md`.

| Área | Endpoints |
|---|---|
| Sesión | `POST /auth/registro` (con `codigo_curso` opcional), `POST /auth/login`, `POST /auth/logout`, `GET /auth/me`, `POST /auth/cambiar-password` |
| Estudiante | `POST /estudiante/inicio`, `POST /estudiante/intento`, `GET /estudiante/historial`, `GET /estudiante/estadisticas`, `POST /chatbot/mensaje`, `POST /estudiante/cursos/unirse`, `GET /estudiante/cursos` |
| Docente | `GET /docente/estudiantes`, `GET /docente/resumen-curso`, `GET /docente/alertas` (los tres con `?curso_id=`), `POST /docente/carga-masiva`, `GET /docente/carga-masiva/plantilla` |
| Cursos | `GET/POST /docente/cursos`, `GET/PUT/DELETE /docente/cursos/{id}` (DELETE archiva), `POST .../regenerar-codigo`, `GET .../estudiantes`, `DELETE .../estudiantes/{student_id}`, `GET .../estudiantes/plantilla`, `POST .../estudiantes/carga`, `GET /docente/cargas-estudiantes/{id}/credenciales` |
| Cuestionarios | `GET/POST /docente/cuestionarios`, `GET/PUT/DELETE /docente/cuestionarios/{id}`, `POST /docente/cuestionarios/{id}/duplicar` |
| Juego en vivo | `POST /juegos`, `GET /juegos/{pin}`, `WS /ws/juegos/{pin}/host`, `WS /ws/juegos/{pin}/jugador` |
| Historial de partidas | `GET /docente/juegos`, `GET /docente/juegos/{pin}`, `GET /docente/juegos/{pin}/exportar` |
| Admin | `/admin/docentes`, `/admin/config/llm`, `/admin/palabras-prohibidas`, `GET /admin/integraciones`, `PUT /admin/integraciones/{plataforma}`, `/admin/integraciones/tokens` |
| Integraciones | `POST /integraciones/kahoot/webhook`, `/integraciones/quizizz/webhook`, `/integraciones/classcraft/resultado` (apagadas por defecto, token `X-Role-Token`) |
| Sistema | `GET /sistema/ia`, `GET /api/info` |

Ejemplo (estudiante):
```bash
TOKEN=$(curl -s -X POST http://127.0.0.1:8000/auth/registro -H "Content-Type: application/json" \
  -d '{"nombre":"Juan Pérez","usuario":"juan.perez","password":"secreto1"}' | jq -r .token)

curl -X POST http://127.0.0.1:8000/estudiante/intento -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"puntaje":75,"tiempo_respuesta":3.2,"tema":"Bases de Datos","errores":["SQL JOIN"]}'
```

El `student_id` siempre sale de la sesión del estudiante; docente/admin leen a cualquiera con `?student_id=`.

### Carga masiva (Excel/CSV)

`POST /docente/carga-masiva` (multipart, campo `archivo`, sesión docente/admin). Columnas: `student_id, nombre, materia,
tema, puntaje, tiempo_respuesta, errores, fecha`. La plantilla se descarga en `GET /docente/carga-masiva/plantilla`
(se regenera con `python generar_plantilla.py`). Con `?curso_id=` solo se aceptan estudiantes matriculados en ese curso.

### Carga de estudiantes por curso (Excel/CSV)

Plantilla en `GET /docente/cursos/{id}/estudiantes/plantilla` (hojas «Estudiantes» e «Instrucciones»); se sube a
`POST /docente/cursos/{id}/estudiantes/carga` (campo `archivo`, `.xlsx` o `.csv`, máximo 500 filas).

| Columna | Obligatoria | Formato |
|---|---|---|
| `cedula` | Sí | Cédula ecuatoriana válida de 10 dígitos (provincia 01-24 o 30, dígito verificador módulo 10). Es la identidad del estudiante |
| `nombres` | Sí | Texto, máx. 60 caracteres |
| `apellidos` | Sí | Texto, máx. 60 caracteres |
| `correo` | No | Correo con formato válido |
| `usuario` | No | 3-30 caracteres `[a-z0-9._-]`; si falta o está ocupado se genera (inicial del nombre + primer apellido, con sufijo numérico si hace falta) |

Las filas válidas se procesan y las inválidas se informan con su número de fila. Si la cédula ya es de un estudiante, solo se
matricula. Las cuentas nuevas reciben una contraseña temporal que se descarga **una sola vez** (`credenciales_id`, vence a los 30 min)
y deben cambiarla al entrar.

### Integraciones (Kahoot, Quizizz, Classcraft)

Apagadas por defecto: el admin las habilita en `PUT /admin/integraciones/{plataforma}` y emite un token en `/admin/integraciones/tokens`.
Los webhooks identifican al estudiante por `usuario` o `cedula` y registran el intento con `origen` = la plataforma. Son una interfaz
receptora preparada: la API de resultados de Kahoot requiere un plan Enterprise de pago y funciona consultando con OAuth2, así que un
servicio intermedio debe obtener los resultados y reenviarlos. Detalle en `ESTADO_ACTUAL.md`.

---

## 🧠 IA - Opciones y Configuración (Fase 2)

Tu agente soporta 3 modos de feedback:

### Modo 1: Análisis Puro (SIN IA) ⭐ Default
```
AI_ENABLED=false
```
Usa análisis estadístico y reglas heurísticas. **Recomendado para trabajo académico.**

### Modo 2: IA Local Gratuita (Ollama)
```
AI_ENABLED=true
AI_PROVIDER=local_ollama
```
1. Instala Ollama: https://ollama.ai
2. Ejecuta: `ollama run mistral`
3. Tu agente usa IA local (sin costos, sin internet)

### Modo 3: IA Cloud (OpenAI/Claude)
```
AI_ENABLED=true
AI_PROVIDER=openai  # o anthropic
AI_MODEL=gpt-4o-mini
OPENAI_API_KEY=sk-proj-xxxxx
```

**Ver `PROPUESTA_ACADEMICA_IA.md` para guía completa de decisión.**

---

## 🎯 Lógica Inteligente (Fase 1)

### Análisis de Tendencia
Compara últimos 3 intentos → "mejorando", "estable", "bajando"

### Detección de Patrones
Identifica qué conceptos fallan más frecuentemente

### Puntos Adaptativos
```
Puntos = Puntaje Base + Bonus
Bonus:
  + 20 pts si mejora
  - 10 pts si baja
  + 10 pts si responde rápido (<3 min)
  + 15-25 pts por racha
```

### Insignias Automáticas
1. **Puntuación Perfecta**: Score = 100
2. **Racha 3 días**: 3 días consecutivos
3. **Racha 7 días**: 7 días consecutivos
4. **Mejora 30 puntos**: Mejora significativa
5. **Consistencia**: 5 intentos sin bajar

### Niveles
- **Bajar**: Si score < 60
- **Mantener**: Si 60 ≤ score < 85
- **Subir**: Si score ≥ 85 + mejorando

---

## 📊 Estructura de Base de Datos

### SQLite
- Archivo: `students.db` (se crea automáticamente)
- Tablas:
  - `student_profiles`
  - `attempt_history`
  - `achievements`
  - `daily_streaks`

### PostgreSQL
- Mismas tablas
- Requiere servidor activo

---

## 🧪 Pruebas

```bash
python -m pytest tests/ -q -p no:warnings   # usan SQLite en memoria, nunca students.db
```

---

## 📝 Estructura del Proyecto

```
chatbot_educativo/
├── main.py                 ✓ Backend FastAPI mejorado
├── database.py             ✓ Config BD (SQLite/PostgreSQL)
├── models.py               ✓ Modelos SQLAlchemy (+ migraciones idempotentes de columnas nuevas)
├── schemas.py              ✓ Validación Pydantic
├── auth.py                 ✓ Sesiones, roles y cuentas de estudiante
├── cuestionarios.py        ✓ Validación y semilla de cuestionarios
├── analytics.py            ✓ Lógica de análisis inteligente
├── frontend/               ✓ SPA React + Vite (el backend sirve frontend/dist)
├── requirements.txt        ✓ Dependencias
├── .env                    ✓ Configuración
├── students.db             (Se crea automáticamente)
└── README.md               (Este archivo)
```

---

## 🔮 Próximos Pasos (Fase 2)

### Integración IA
```python
# Con Claude o OpenAI
# Generar retroalimentación más personalizada
# Análisis profundo de conceptos débiles
```

### Panel Docente
```
Visualizar:
- Estudiantes con dificultades
- Temas problemáticos
- Reportes automáticos
```

---

## ⚙️ Troubleshooting

### Error: "ModuleNotFoundError"
```bash
pip install -r requirements.txt
```

### Error: "CORS error"
- El CORS ya está permitido para todas las rutas
- Verificar que el servidor está en `http://127.0.0.1:8000`

### Base de datos no se crea
- Verificar permisos de escritura en la carpeta
- Para PostgreSQL: verificar que el servidor está corriendo

### Frontend no conecta
- Abrir DevTools (F12)
- Verificar Console por errores
- Asegurar que `main.py` está corriendo con `--reload`

---

## 📚 Referencias Académicas

- **Gamificación**: Baldrich et al. (2024), Simsek (2024)
- **Aprendizaje Adaptativo**: Coursera Staff (2025)
- **Agentes IA**: Limited (2025), Anglen (2024)

---

## 👩‍🎓 Autor

**Cedeño Parrales Ambar Samantha**  
Trabajo de Titulación - Ingeniería en Tecnología de la Información  
Universidad Laica "Eloy Alfaro" de Manabí  
2025(2)

---

## 📄 Licencia

Proyecto académico. Uso libre para fines educativos.

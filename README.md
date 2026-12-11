# 🤖 Agente Educativo Inteligente - Fase 1

Agente IA para plataformas gamificadas educativas. Prototipo académico con análisis inteligente del desempeño estudiantil.

## 📋 Estado Actual

**Fase 1 Completa**: Base de datos + Análisis + Lógica adaptativa
**Fase 2 Completa**: Integración IA opcional + Endpoints de plataformas

### ✅ Implementado:
- ✓ SQLite + PostgreSQL support (configurable)
- ✓ Modelos SQLAlchemy (StudentProfile, AttemptHistory, Achievement, DailyStreak)
- ✓ Análisis inteligente sin IA (tendencias, patrones de error)
- ✓ Sistema de puntos adaptativos
- ✓ Racha diaria
- ✓ Insignias automáticas (5 tipos)
- ✓ Frontend mejorado con captura de datos completa
- ✓ Endpoints profesionales con respuestas estructuradas
- ✓ **NUEVO**: Integración opcional IA (OpenAI/Claude)
- ✓ **NUEVO**: Endpoints para plataformas (Kahoot, Quizizz, Classcraft)

### 📅 Próximas Fases:
- [ ] Fase 3: Panel docente con visualizaciones
- [ ] Fase 3: Desafíos personalizados
- [ ] Fase 3: Exportación de reportes

### ⚙️ Opciones de IA:
**Lee `PROPUESTA_ACADEMICA_IA.md` para elegir tu estrategia:**
- **Opción 1 (Recomendado)**: Sin IA integrada - Análisis puro + Integración simulada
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
Abrir en navegador: file:///c:/chatbot_educativo/index.html
```

### Flujo de uso (Estudiante)

1. **Registrar intento**:
   - ID Estudiante: `A01` (se crea automáticamente)
   - Nombre (opcional)
   - Puntaje: 0-100
   - Tiempo de respuesta (segundos)
   - Tema (Ej: "Bases de Datos")
   - Errores encontrados (seleccionar o escribir custom)

2. **Recibir feedback inteligente**:
   - Mensaje adaptativo basado en análisis
   - Recomendación específica
   - Puntos obtenidos (adaptativos)
   - Insignias desbloqueadas (si aplica)

3. **Ver progreso**:
   - Puntos totales
   - Racha de días
   - Nivel actual
   - Promedio de desempeño

---

## 🔌 API Endpoints

### 1. Iniciar Sesión Estudiante
```
GET /estudiante/inicio?student_id=A01&nombre=Juan
```
**Respuesta**: Perfil del estudiante (crea si no existe)

### 2. Procesar Intento (MAIN)
```

### 3. Conversar con memoria interna del chatbot
```bash
POST /chatbot/mensaje
Content-Type: application/json

{
  "student_id": "A01",
  "nombre": "Juan Pérez",
  "mensaje": "¿Qué debo repasar de SQL?"
}
```

El chatbot guarda el historial de mensajes por estudiante y usa ese contexto para responder.
POST /estudiante/intento
Content-Type: application/json

{
  "student_id": "A01",
  "nombre": "Juan Pérez",
  "puntaje": 75,
  "tiempo_respuesta": 3.2,
  "tema": "Bases de Datos",
  "errores": ["SQL JOIN", "Sintaxis"]
}
```

**Respuesta**:
```json
{
  "mensaje": "¡Excelente! Mejoraste 15 puntos respecto al intento anterior.",
  "recomendacion": "Enfócate en: SQL JOIN, Sintaxis",
  "nivel": "subir",
  "puntos_obtenidos": 85,
  "insignias_desbloqueadas": ["racha_3_dias"]
}
```

### 3. Obtener Historial/Progreso
```
GET /estudiante/historial?student_id=A01
```

### 4. Obtener Estadísticas Completas
```
GET /estudiante/estadisticas?student_id=A01
```

### 5. Estado del Sistema IA (Fase 2)
```
GET /sistema/ia
```
**Respuesta**: Estado de la capa IA (habilitada, proveedor, modo)

---

## 🔗 Endpoints de Integración con Plataformas Gamificadas

Tu agente puede conectarse a plataformas gamificadas educativas existentes como Kahoot, Quizizz, Classcraft, etc.

### Integración Kahoot (Simulada)
```
POST /integraciones/kahoot/resultado?student_id=A01&score=75&topic=SQL
```
Simula un webhook desde Kahoot. En producción, Kahoot enviaría estos datos automáticamente.

**Respuesta**: Feedback + acciones para Kahoot (mostrar insignia, siguiente nivel, etc.)

### Integración Quizizz
```
POST /integraciones/quizizz/resultado?student_id=A01&score=82&topic=Algoritmos
```

### Integración Classcraft
```
POST /integraciones/classcraft/resultado?student_id=A01&score=88&topic=Python
```

### Documentación de Integraciones
```
GET /integraciones/documentacion
```
Retorna guía completa de cómo integrar con cada plataforma.

### Test Simulado
```
GET /integraciones/test-kahoot
```
Simula 3 estudiantes haciendo un quiz en Kahoot. Útil para demos.

**Ver `INTEGRACION_PLATAFORMAS.py` para documentación completa.**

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

## 🧪 Pruebas Rápidas

### Test 1: Crear estudiante
```bash
curl "http://127.0.0.1:8000/estudiante/inicio?student_id=A01&nombre=Juan"
```

### Test 2: Procesar intento
```bash
curl -X POST "http://127.0.0.1:8000/estudiante/intento" \
  -H "Content-Type: application/json" \
  -d '{
    "student_id": "A01",
    "puntaje": 85,
    "tema": "SQL",
    "errores": ["JOIN"]
  }'
```

### Test 3: Ver historial
```bash
curl "http://127.0.0.1:8000/estudiante/historial?student_id=A01"
```

---

## 📝 Estructura del Proyecto

```
chatbot_educativo/
├── main.py                 ✓ Backend FastAPI mejorado
├── database.py             ✓ Config BD (SQLite/PostgreSQL)
├── models.py               ✓ Modelos SQLAlchemy
├── schemas.py              ✓ Validación Pydantic
├── analytics.py            ✓ Lógica de análisis inteligente
├── index.html              ✓ Frontend mejorado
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

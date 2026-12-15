# Resumen Ejecutivo — Agente Educativo Inteligente

## Proyecto de titulación

**Modelo Metodológico para la Integración de Agentes Inteligentes en Plataformas Gamificadas Educativas**

Prototipo funcional multi-rol desarrollado como validación técnica del modelo metodológico. Integra analítica determinista del aprendizaje, gamificación con juego en vivo propio, gestión académica por cursos y períodos, y un asistente contextual configurable (motor de reglas por defecto o LLM opcional).

---

## Estado actual del prototipo

| Dimensión | Implementación verificada |
|---|---|
| **Arquitectura** | Backend REST + WebSockets en FastAPI/SQLAlchemy; SPA en React + Vite + Tailwind servida desde `frontend/dist`. |
| **Roles y seguridad** | `estudiante`, `docente` y `admin` con sesiones Bearer, RBAC estricto, cambio obligatorio de contraseñas temporales, restablecimiento de clave por docente/admin, rate limiting en memoria y CORS por orígenes explícitos. |
| **Organización académica** | Períodos académicos con gestión de vigencia/cierre y cursos con código de inscripción, archivado/restauración y matrícula individual o masiva (Excel/CSV con validación de cédula ecuatoriana). |
| **Evaluación gamificada** | Estudio de cuestionarios, juego en vivo por PIN y WebSockets con consola host, registro automático de resultados al finalizar, historial por curso y exportación a `.xlsx`. |
| **Diagnóstico pedagógico** | Motor determinista (`analytics.py`) que calcula tendencias, dominio por tema, patrones de error, perfil de velocidad de respuesta, plan de estudio priorizado, alertas de riesgo y grupos de refuerzo. |
| **Asistente contextual** | Panel lateral disponible para los tres roles con memoria conversacional por usuario, contexto de pantalla/curso y **prompt base del sistema editable** desde administración. |
| **Integraciones externas** | Interfaces receptoras preparadas para Kahoot, Quizizz y Classcraft (apagadas por defecto, con tokens de servicio revocables). |
| **Verificación** | 238 tests automatizados de backend (+ 136 subtests) en verde sobre SQLite en memoria y compilación de producción frontend en verde. |

---

## Arquitectura de alto nivel

```text
Estudiantes / Docentes / Admin
              │
              ▼
  [SPA React + Vite + Tailwind]
  (Paneles por rol + Asistente contextual + Juego en vivo)
              │  REST (Bearer) / WebSockets
              ▼
      [Backend FastAPI]
   ┌──────────┼──────────┬─────────────────────┐
   ▼          ▼          ▼                     ▼
[RBAC &    [Cursos,    [Juego en vivo      [Webhooks externos
 Sesión]   Períodos,   (salas en memoria    preparados: Kahoot,
           Excel/CSV]   + snapshot BD)]     Quizizz, Classcraft]
              │          │                     │
              └──────────┴──────────┬──────────┘
                                    ▼
                 [Motor Pedagógico + Gamificación]
                    (analytics.py + SQLAlchemy)
                                    │
                                    ▼
                 [Motor de Respuestas (ai_engine.py)]
             Reglas deterministas (default) │ LLM opcional
```

---

## Estrategia de IA configurable

El prototipo desacopla la lógica pedagógica del proveedor de lenguaje y permite elegir entre tres modos desde `.env` o desde **Administración → Motor IA** (incluyendo edición del prompt del sistema):

| Modo | Configuración | Costo | Transparencia académica | Estado |
|---|---|---|---|---|
| **1. Reglas deterministas (recomendado por defecto)** | `AI_ENABLED=false` | $0 | Total (100% auditable y reproducible) | Activo por defecto |
| **2. LLM local (Ollama)** | `AI_ENABLED=true`, `AI_PROVIDER=local_ollama` | $0 | Alta (sin dependencia de nube) | Listo para activar |
| **3. LLM en la nube (OpenAI / Anthropic / Gemini)** | `AI_ENABLED=true`, `AI_PROVIDER=openai\|anthropic\|gemini` | Variable | Media (depende de API externa) | Listo para activar |

> El detalle metodológico de la comparativa se encuentra en `PROPUESTA_ACADEMICA_IA.md` y `OPCIONES_SIN_IA.md`.

---

## Aporte técnico al modelo metodológico

1. **Integración completa del ciclo educativo**: los datos no dependen únicamente de cargas manuales; los juegos en vivo propios y las importaciones masivas alimentan el mismo pipeline analítico que los intentos individuales.
2. **Diagnóstico accionable, no solo puntajes**: además de promedios y puntos, el sistema identifica perfiles de velocidad (`impulsivo`, `bloqueado`, `fluido`, `reflexivo`, `equilibrado`), temas con menor dominio, planes de estudio priorizados y grupos de refuerzo para el docente.
3. **Agente consciente del rol y la pantalla**: un estudiante recibe acompañamiento pedagógico, un docente obtiene diagnósticos y alertas acotadas a sus cursos, y un administrador supervisa el estado global y la configuración del motor IA.
4. **Gobernanza y transparencia**: el administrador controla qué integraciones están encendidas, emite/revoca tokens de acceso y ajusta el comportamiento del asistente mediante un prompt base versionable/restaurable.

---

## Alcance y limitaciones del prototipo (transparencia para defensa)

Conviene presentar explícitamente los límites actuales como decisiones de alcance de prototipo y líneas de trabajo futuro:

- **Despliegue de un solo proceso**: el estado de las salas de juego en vivo, el rate limiter y los enlaces temporales de credenciales masivas residen en la memoria del proceso (escalar a múltiples workers requiere Redis).
- **Integraciones externas preparadas, no nativas**: las rutas de Kahoot, Quizizz y Classcraft están apagadas por defecto y actúan como interfaz receptora preparada; conectar plataformas comerciales reales exige planes pagos y un servicio conector intermedio.
- **Motor de base de datos verificado**: los modelos y migraciones contemplan SQLite y PostgreSQL, pero la verificación automatizada se ejecutó sobre SQLite.
- **Acciones previas a demostración**: realizar un recorrido manual E2E en navegador por los tres roles y cambiar las credenciales semilla del administrador (`admin` / `changeme123`).

---

## Documentos de referencia

- `README.md`: guía de instalación, uso por rol, endpoints y estructura del repositorio.
- `ESTADO_ACTUAL.md`: contrato técnico detallado de rutas, modelos, migraciones y pantallas.
- `PENDIENTES.md`: lista priorizada de verificaciones pendientes, limitaciones y deuda técnica.
- `PROPUESTA_ACADEMICA_IA.md` y `OPCIONES_SIN_IA.md`: sustento académico sobre el uso o prescindencia de LLMs.

---

**Última actualización**: 15 de diciembre de 2026

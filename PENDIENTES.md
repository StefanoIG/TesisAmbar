# Pendientes y problemas conocidos

Estado al **2026-12-15**, rama `main`. Complementa a `ESTADO_ACTUAL.md` (qué hay y contrato de API); este documento concentra **qué falta verificar**, **qué limitaciones arquitectónicas deben documentarse** y **qué deuda técnica permanece abierta**, ordenado por prioridad.

**Verificado hoy**: 238 tests de backend (+ 136 subtests) en verde sobre SQLite en memoria y `npm run build` de producción sin errores.

---

## 1. Prioritarios antes de mostrar o entregar

| # | Pendiente | Impacto | Acción recomendada |
|---|---|---|---|
| 1.1 | **Recorrido manual E2E en navegador por cada rol.** Las funciones recientes (períodos, cursos con restauración, estudio de cuestionarios, consola de juego en vivo, asistente multi-rol y editor de prompt) se validaron por tests de API y build, no con recorrido visual completo en navegador. | Pueden quedar detalles visuales, de foco/teclado o de flujo en vivo que la API no detecta. | Recorrer los tres roles en navegador: admin (períodos, docentes, prompt LLM, integraciones), docente (curso, carga de estudiantes, cuestionario, partida en vivo con 2-3 dispositivos, historial/exportación, reset de contraseña) y estudiante (registro/cambio de clave, juego, progreso con gráfico, asistente). |
| 1.2 | **Credenciales admin por defecto** (`admin` / `changeme123` en `auth.py`). | Cualquier persona que conozca el repositorio puede ingresar como administrador. | Definir `ADMIN_SEED_USERNAME` y `ADMIN_SEED_PASSWORD` en `.env` (o cambiar la contraseña del admin) antes de cualquier demo o entrega. |
| 1.3 | **Evaluación con proveedor LLM real (si se presenta con IA activa).** La IA viene apagada por defecto (`AI_ENABLED=false`) y opera sobre el motor determinista de reglas. | Si en la defensa se activa un proveedor externo o Ollama, conviene haber medido latencia, formato de respuesta y efecto del prompt personalizado. | Hacer una prueba controlada con el proveedor elegido (Ollama / OpenAI / Anthropic / Gemini) y ajustar `ai_system_prompt` si hace falta. |

---

## 2. Limitaciones de arquitectura (documentarlas en la tesis)

- **Estado del juego en vivo en memoria de un solo proceso** (`main.py`):
  - Si el servidor se reinicia a mitad de una partida, la sala activa se pierde porque las respuestas se persisten al terminar.
  - No soporta múltiples workers ni instancias horizontales; escalarlo requiere un broker compartido como Redis (pub/sub).
- **Credenciales de la carga masiva de estudiantes en memoria** (`estudiantes_carga.py`):
  - Un reinicio del servidor dentro de la ventana de 30 minutos invalida el enlace de descarga única; la recuperación consiste en restablecer contraseñas o repetir la carga.
- **Rate limiter en memoria de un solo proceso** (`InMemoryRateLimiter` en `main.py`):
  - Protege login, registro, consultas de PIN, chat y asistente en despliegues de un proceso, pero no comparte contadores entre múltiples workers.
- **Procesamiento síncrono al cerrar una partida**:
  - Los intentos de todos los estudiantes identificados se registran y analizan al finalizar la partida. Con un LLM externo activo y un grupo grande, el cierre puede tardar varios segundos.
- **Hash PBKDF2 en la carga masiva de estudiantes**:
  - 200 000 iteraciones tardan ~0,1 s por cuenta; 500 cuentas nuevas pueden tomar entre 30 y 60 s (corre en hilo separado para no bloquear el loop principal).
- **Verificación ejecutada solo sobre SQLite**:
  - Las migraciones y modelos están escritos para SQLite y PostgreSQL, pero la batería de 238 tests y las pruebas de humo se ejecutaron únicamente contra SQLite.
- **Integraciones externas (Kahoot, Quizizz, Classcraft) como interfaces receptoras preparadas**:
  - Están apagadas por defecto y requieren un servicio intermedio que obtenga resultados y los reenvíe con `X-Role-Token`.
  - La API real de resultados de Kahoot requiere plan Enterprise y consulta OAuth2 (no ofrece webhook nativo). Presentarlas con ese alcance en la defensa.

---

## 3. Seguridad (consideraciones de prototipo vs. producción)

- **Tokens de sesión en `localStorage`**: adecuado para un prototipo académico, pero vulnerable ante un eventual XSS. En un entorno productivo convendría migrar a cookies `HttpOnly` + `SameSite` + CSRF.
- **Revocación definitiva de tokens de integración** (decisión de diseño): un token revocado no puede reactivarse; debe emitirse uno nuevo.
- **Sin correo de autorrecuperación**: el restablecimiento de contraseñas de estudiantes existe desde docente/admin (`POST /docente/estudiantes/{student_id}/reset-password`), pero no hay envío de correo electrónico autoservicio.

---

## 4. Alcance funcional no implementado (mejoras futuras)

### Juego en vivo y cuestionarios
- Solo preguntas de opción múltiple (2 a 4 opciones); sin verdadero/falso dedicado, respuesta múltiple ni pregunta abierta.
- Sin carga de imágenes en enunciados u opciones.
- Puntaje fijo por acierto (sin bonificación por velocidad).
- Si el host termina antes, el puntaje se calcula sobre las preguntas que se llegaron a abrir.
- Un invitado que pierde su `jugador_token` no puede reutilizar su apodo en la misma partida (los estudiantes con cuenta sí recuperan su lugar).
- Partidas muy antiguas anteriores a la migración de snapshots no aparecen en el historial.

### Cursos y gestión académica
- No hay edición de datos de estudiante (nombre, correo) desde la interfaz ni traslado masivo de estudiantes entre cursos.
- Los cuestionarios pertenecen al docente y se reutilizan entre cursos (no están atados a un curso fijo).

---

## 5. Deuda técnica opcional

- **`datetime.utcnow()` obsoleto en Python 3.12+**: genera advertencias de deprecación en `main.py`, `models.py`, `auth.py`, `periodos.py` y módulos auxiliares. Conviene migrar gradualmente a `datetime.now(timezone.utc)`.
- **Columna legacy sin uso**: `student_profiles.device_key_hash` sigue en la tabla por compatibilidad hacia atrás.
- **Rutas eliminadas con POST responden 405 en vez de 404** porque la ruta comodín del SPA captura rutas no coincidentes (impacto menor).
- **Sin tests automatizados de frontend**: solo el backend cuenta con suite automatizada (238 tests). Sumar Vitest + Testing Library cubriría regresiones de UI.
- **Sin pipeline de CI**: los tests y el build se ejecutan manualmente.
- **`npm audit` en `frontend/`**: vulnerabilidad moderada en `esbuild` (afecta únicamente al servidor de desarrollo de Vite, no al bundle de producción; resolverla implica subir Vite a versión mayor).
- **Versiones fijadas de SDKs opcionales**: revisar `anthropic==0.51.0` y `openai==1.79.0` si se habilitan proveedores cloud.
- **Documentación de tesis y guías secundarias**:
  - Revisar `PROPUESTA_ACADEMICA_IA.md` y `OPCIONES_SIN_IA.md` si se citan junto con la memoria de titulación.
  - Preparar para el documento de tesis: diagrama de arquitectura, diagrama entidad-relación (18 tablas), flujo WebSocket del juego en vivo y sección de limitaciones (sección 2).

---

## 6. Resueltos recientemente (referencia)

- Commits organizados por unidad de trabajo sobre `main` (incluyendo períodos, asistente multi-rol, prompt editable y rediseño de estudios de UI).
- Rate limiting en memoria sobre login, registro, consulta de PIN, chat y asistente (`InMemoryRateLimiter`).
- Restablecimiento de contraseñas de estudiantes desde docente/admin (`POST /docente/estudiantes/{student_id}/reset-password`).
- Exposición de `origen` en `/estudiante/estadisticas` y visualización con `GraficoEvolucion` en `ProgresoPanel.jsx`.
- Eliminación del build legacy en la raíz del repositorio (`index.html` y `assets/`).

---

## 7. Orden sugerido para cerrar entrega

1. Ejecutar el recorrido manual E2E en navegador por los tres roles (1.1) y corregir cualquier detalle visual o de interacción.
2. Cambiar las credenciales por defecto del administrador antes de la demostración (1.2).
3. Si se mostrará el modo con LLM, validar una prueba controlada con el proveedor elegido (1.3).
4. Completar los diagramas de arquitectura, BD y limitaciones para la memoria de tesis (sección 2 y 5).

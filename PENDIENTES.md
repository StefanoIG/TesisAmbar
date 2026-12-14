# Pendientes y problemas conocidos

Estado al 2026-12-14, rama `integracion-codex`. Complementa a `ESTADO_ACTUAL.md` (qué hay y el contrato de la API); este documento lista **qué falta** y **qué está mal o es frágil**, ordenado por prioridad.

Verificado hoy: 176 tests de backend en verde, `npm run build` sin errores, pruebas de humo HTTP + WebSocket de punta a punta contra una copia de `students.db`.

---

## 1. Bloqueantes antes de mostrar o entregar

| # | Problema | Impacto | Qué hacer |
|---|---|---|---|
| 1.1 | **Nada está commiteado.** Hay ~64 archivos modificados o nuevos sin commit sobre `ef8390b`. | Un borrado accidental o un fallo del disco pierde todo el trabajo. | Revisar el diff y commitear por unidades (backend juego, cuentas, cursos, integraciones, frontend, rediseño). |
| 1.2 | **La interfaz no se recorrió en un navegador.** Solo se capturaron la portada, el chat y la pantalla del jugador. Las pantallas con sesión (docente, admin, estudiante) se verificaron por API, no visualmente. | Puede haber errores de interfaz que la API no muestra. | Recorrer cada rol: crear curso, cargar estudiantes, crear cuestionario, jugar una partida con 2 o 3 dispositivos, revisar historial y exportación. |
| 1.3 | **Sin revisión de código independiente.** El código lo escribieron varios agentes en secuencia. | Riesgo de inconsistencias entre módulos que los tests no cubren. | Hacer una revisión completa del diff antes del commit final. |
| 1.4 | **Admin con credenciales por defecto** (`admin` / `changeme123`, `auth.py:149`). | Cualquiera que conozca el repo entra como admin. | Definir `ADMIN_SEED_USERNAME` y `ADMIN_SEED_PASSWORD` en `.env` antes de cualquier demo pública. |

## 2. Limitaciones de arquitectura (documentarlas en la tesis)

- **El juego en vivo vive en la memoria de un solo proceso** (`# ponytail:` en `main.py`).
  - Si el servidor se reinicia a mitad de partida, la partida se pierde, porque las respuestas se guardan al terminar.
  - No funciona con varios workers ni instancias. Escalarlo requiere Redis (pub/sub) o similar.
- **Las credenciales de la carga masiva viven en memoria** (`estudiantes_carga.py`). Un reinicio dentro de los 30 minutos pierde la descarga pendiente; la única salida es volver a hacer la carga.
- **Procesamiento síncrono al cerrar la partida.** Los intentos de todos los estudiantes se crean al terminar. Con la IA activada y muchos estudiantes, puede frenar el servidor unos segundos.
- **La carga masiva de estudiantes es lenta por diseño.** El hash PBKDF2 de 200 000 iteraciones tarda ~0,1 s por cuenta, así que 500 filas tardan entre 30 y 60 s. Corre en un hilo aparte y no bloquea el juego.
- **No se probó con PostgreSQL.** Toda la verificación fue con SQLite. Las migraciones están escritas para ambos motores, pero solo se ejecutaron en SQLite.
- **Las integraciones (Kahoot, Quizizz, Classcraft) son interfaces preparadas, no integraciones reales.**
  - Reciben webhooks con un formato propio.
  - La Kahoot Results API real exige plan Enterprise y funciona al revés: el sistema consulta los resultados con OAuth2.
  - Están apagadas por defecto y la interfaz lo dice. Presentarlas así en la defensa, no como funcionales.

## 3. Seguridad

- **Sin límite de intentos** en `/auth/login` ni en `/auth/registro`. Se puede probar contraseñas por fuerza bruta o crear cuentas masivamente.
- **Sin recuperación de contraseña.** Si un estudiante olvida la suya, no hay flujo para restablecerla, ni siquiera desde el admin o el docente.
- **Tokens de sesión en `localStorage`.** Es aceptable para un prototipo, pero queda expuesto ante un XSS. La alternativa es usar cookies `HttpOnly`.
- **La revocación de tokens de integración es definitiva** (decisión tomada). Para volver a integrar hay que crear un token nuevo.

## 4. Funcionalidad que falta

### Juego en vivo
- Los tipos de pregunta son solo de opción múltiple (2 a 4 opciones). No hay verdadero/falso dedicado, respuesta múltiple ni respuesta abierta.
- No hay imágenes en las preguntas.
- El puntaje es fijo: 100 por acierto, sin bonificación por velocidad.
- Si el docente termina antes, el puntaje se calcula sobre las preguntas que se llegaron a abrir, no sobre el total del cuestionario.
- Un invitado que pierde su `jugador_token` no puede volver a usar su apodo en esa partida. Los estudiantes con cuenta sí recuperan su lugar.
- Las 5 partidas creadas antes de la migración no aparecen en el historial, porque no tienen guardadas sus preguntas.

### Cursos y estudiantes
- La gestión es individual: no se puede editar un estudiante (nombre, correo) desde la interfaz, ni mover estudiantes entre cursos de una sola vez.
- Los cuestionarios no se asocian a un curso; son del docente y se reutilizan entre cursos.

### Progreso y analíticas
- `/estudiante/estadisticas` no expone el campo `origen`, así que la interfaz no distingue los intentos que vienen de un juego en vivo, de la carga masiva o de una integración.
- No hay gráficos de evolución en el panel docente ni en el progreso del estudiante; solo tablas e indicadores.
- La IA está apagada por defecto (`AI_ENABLED=false`) y se usan reglas. No se evaluó la calidad de las respuestas con un proveedor real.

## 5. Deuda técnica

- **`datetime.utcnow()` está obsoleto en Python 3.12+.** Hay unas 45 ocurrencias (`main.py`, `models.py`, `auth.py`, etc.) que generan cientos de advertencias en los tests. Hay que reemplazarlas por `datetime.now(timezone.utc)`.
- **Quedan restos en la base de datos.** Las columnas del mecanismo `device_key` siguen existiendo sin uso. No se borraron para no perder datos.
- **Hay un build viejo commiteado en la raíz del repo** (`index.html` y `assets/`). Es anterior a `frontend/dist`, confunde y conviene eliminarlo.
- **Las rutas eliminadas responden 405 en vez de 404** cuando se las llama con POST, porque la ruta comodín del frontend captura esas URLs. Es menor.
- **El frontend no tiene tests.** Solo el backend tiene pruebas automáticas; sería bueno sumar Vitest + Testing Library para los flujos clave.
- **No hay CI.** Los tests no corren automáticamente con cada cambio.
- **`npm audit`:** 1 vulnerabilidad moderada en `esbuild` (solo afecta al servidor de desarrollo, no a producción). Corregirla requiere actualizar Vite a una versión mayor.
- **`anthropic==0.51.0` y `openai==1.79.0` están fijados en versiones viejas.** Hay que revisarlos antes de activar la IA.

## 6. Documentación

- `README.md`, `RESUMEN_EJECUTIVO.md`, `PROPUESTA_ACADEMICA_IA.md` y `OPCIONES_SIN_IA.md` pueden tener descripciones de las integraciones y del flujo de estudiantes anteriores al modelo actual (cuentas, cursos, juego propio). Hay que revisarlos y alinearlos con `ESTADO_ACTUAL.md`.
- Para la tesis falta documentar:
  - el diagrama de arquitectura;
  - el modelo de datos (tablas nuevas: cursos, matrículas, cuestionarios, participaciones);
  - el flujo del juego en vivo con WebSockets;
  - las limitaciones de la sección 2.

## 7. Orden sugerido

1. Recorrer la interfaz en el navegador y corregir lo que aparezca (1.2).
2. Revisar el código y hacer los commits (1.1 y 1.3).
3. Cambiar las credenciales del admin (1.4).
4. Agregar límite de intentos en login y registro, y una forma de restablecer contraseñas desde el docente o el admin (sección 3).
5. Exponer `origen` en las estadísticas y agregar gráficos de progreso (sección 4).
6. Reemplazar `utcnow()`, borrar el build viejo de la raíz y alinear la documentación (secciones 5 y 6).

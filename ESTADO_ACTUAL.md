# Estado actual del proyecto (rama `integracion-codex`)

Nota de avance para retomar desde otra PC. No es documentación de la tesis — es una bitácora de trabajo.

## Qué ya está hecho y probado

- Backend FastAPI saneado: bugs de lógica (flush, insignias, racha, idempotencia), seguridad
  (CORS, XSS, auth por rol, tokens de integración con expiración/revocación en vez de un secreto
  fijo en `.env`), y un sistema de "device key" que evita que cualquiera escriba el ID de otro
  estudiante y le altere el progreso.
- Frontend reescrito completo en React + Vite + Tailwind (antes era HTML plano sin tabs).
- Login-o-invitado y protección de rutas: Chat/Estudiante siguen sin login (decisión documentada,
  "no cuenta"); Integraciones/Admin/Docente requieren sesión de docente o admin.
- Simulación de Kahoot/Quizizz en la tab Integraciones (`QuizPlayer.jsx` + `preguntasQuiz.js`):
  mini-quiz jugable que calcula el resultado solo y lo manda al webhook existente. Esto se construyó
  ANTES de confirmar que Kahoot no tiene API gratuita utilizable — ver sección siguiente.

## Decisión del dueño del proyecto (2026-12-13/14)

Se confirmó que la Kahoot Results API real existe (`results.kahoot.com/openapi`, OAuth2 client
credentials) pero requiere plan Enterprise pago — no es viable para este prototipo. Decisión: en vez
de seguir simulando una integración externa, construir un sistema de juego en vivo PROPIO (tipo
Kahoot), con WebSockets, enlace/PIN compartible, estudiante logueado-o-invitado, y moderación de
apodos por el admin.

Tareas completas: `odd/` no se usó como carpeta formal en este repo — el tracking de esta feature
vive en el scratchpad de la sesión (`odd_juego_en_vivo.md`), no en el repo. Resumen del plan:

- [x] T1-T4 (backend): modelos `GameSession`/`BannedNickname`, endpoints `POST /juegos`,
      `GET /juegos/{pin}`, WebSocket `/ws/juegos/{pin}/host` y `/ws/juegos/{pin}/jugador`, CRUD
      admin de palabras prohibidas (`/admin/palabras-prohibidas`). **80 tests en verde**
      (`tests/test_juego_en_vivo.py`, 12 nuevos). Banco de preguntas fijo en `main.py`
      (`PREGUNTAS_JUEGO`), reusa el mismo shape que `frontend/src/data/preguntasQuiz.js`.
- [ ] T5-T7 (frontend): consola del host, pantalla de jugador por link público, tab admin para
      palabras prohibidas. **PENDIENTE — no arrancado todavía.**
- [ ] T8: decidir qué hacer con la simulación Kahoot/Quizizz existente (`QuizPlayer.jsx`,
      `IntegracionesTab.jsx`, webhooks `/integraciones/...`) — ¿se retira a favor del juego en vivo
      propio, o se deja como alternativa/histórico? **Sin decidir todavía.**

### Contrato del backend del juego en vivo (para quien construya el frontend)

- `POST /juegos` (requiere sesión docente/admin) → `{pin, link}`. `link` es ruta relativa
  (`/juego/{pin}`), el frontend arma la URL completa.
- `GET /juegos/{pin}` (público) → `{existe, estado, jugadores_conectados}`. PIN inexistente:
  `existe: false` con 200 (no 404).
- `WS /ws/juegos/{pin}/host?token=<token de sesión>` — solo el docente que creó la sala. Manda
  `{"tipo": "siguiente_pregunta"}` o `{"tipo": "terminar"}`. Recibe `jugador_unido`,
  `jugador_respondio`, `ranking` (con `terminada: bool`).
- `WS /ws/juegos/{pin}/jugador` — primer mensaje del cliente:
  `{"apodo": "...", "student_id": "..."?, "device_key": "..."?}`. Si `student_id` viene sin
  `device_key` válida: error y cierre (mismo criterio que el resto del sistema). Sin `student_id`:
  invitado. Recibe `pregunta` (sin la respuesta correcta) y `ranking`. Manda
  `{"tipo": "responder", "opcion_index": N}`.
- Importante: el `ranking` de cierre de una pregunta se manda UNA sola vez (al cerrarse sola
  cuando todos responden, o al forzar el host el avance si todavía no se había cerrado) — nunca las
  dos veces. Los jugadores lo reciben siempre, el host también.
- Al terminar la partida: cada jugador identificado con `student_id` válido genera un intento real
  (vía el mismo pipeline de analíticas existente — puntos, racha, insignias se actualizan de
  verdad). Los invitados no persisten nada.
- Límite conocido documentado en el código (`main.py`, comentario `# ponytail:`): el estado de la
  partida en vivo vive en memoria de un solo proceso — no sirve para múltiples workers/instancias.

## Cómo correr el proyecto

```bash
# backend (requiere un venv con requirements.txt instalado)
python -m pytest tests/ -q          # 80 tests, ~7s

# frontend
cd frontend
npm install
npm run build                        # o npm run dev para desarrollo
```

Credenciales admin por defecto: `admin` / `changeme123` (variables `ADMIN_SEED_USERNAME` /
`ADMIN_SEED_PASSWORD`) — **cambiarlas antes de mostrarle el proyecto a nadie más.**

## Próximo paso

Construir el frontend del juego en vivo (T5-T7) contra el contrato de arriba, y recién ahí decidir
T8 junto con el dueño del proyecto.

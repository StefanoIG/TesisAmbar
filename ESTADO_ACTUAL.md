# Estado actual del proyecto (rama `integracion-codex`)

Bitácora de trabajo para retomar desde otra PC (no es documentación de la tesis).

## Qué hay

- Backend FastAPI (`main.py`, `models.py`, `schemas.py`, `auth.py`, `cuestionarios.py`, `cursos.py`, `estudiantes_carga.py`,
  `integraciones.py`, `analytics.py`, `ai_engine.py`).
- Frontend React + Vite + Tailwind en `frontend/` (el backend sirve `frontend/dist` si existe; JSON informativo en `GET /api/info`).
- Roles: `estudiante` (registro público), `docente` y `admin` (el admin crea docentes).
- Cuestionarios del docente + juego en vivo propio (PIN, WebSockets) + historial/exportación.
- Cursos con código de inscripción, matrícula de estudiantes (por código o por carga masiva de Excel) y partidas por curso.
- Integraciones con Kahoot/Quizizz/Classcraft: **restauradas pero apagadas por defecto** y controladas por el admin (ver abajo).
  Se conserva la carga masiva de resultados desde Excel/CSV.
- El mecanismo de device key / `X-Device-Key` fue eliminado: el estudiante se identifica por su sesión.

## Contrato del backend

### Sesión y roles
- Token de sesión: `POST /auth/login` o `POST /auth/registro` → `{token, role, username, nombre?, student_id?, debe_cambiar_password}`
  (`nombre`/`student_id` solo para estudiantes; `debe_cambiar_password` es `true` para cuentas creadas por carga masiva hasta que cambien la clave).
  `GET /auth/me` también devuelve `debe_cambiar_password`. Se envía como `Authorization: Bearer <token>`. TTL 12 h.
- `POST /auth/registro` (público) `{nombre, usuario, password, codigo_curso?}`: usuario 3-30 `[a-z0-9._-]` (sin distinguir mayúsculas; se guarda en
  minúscula), password ≥ 6, nombre obligatorio. 422 con mensaje en español; 409 si el usuario ya existe (también contra docentes/admin).
  Crea la cuenta + `StudentProfile` con `student_id = "est-<usuario>"` y deja la sesión iniciada. Con `codigo_curso` (sin distinguir
  mayúsculas) también lo matricula; un código inexistente o de un curso archivado da 422 y **no** se crea la cuenta.
- `GET /auth/me` (cualquier rol), `POST /auth/logout`.
- `POST /auth/cambiar-password` (cualquier rol) `{password_actual, password_nueva}`: nueva ≥ 6 y distinta de la actual (422), actual incorrecta (400);
  apaga `debe_cambiar_password`. Mientras la bandera esté en `true`, `require_estudiante` (y el historial/estadísticas y el WS de partidas)
  responden `403 {"detail": "Debes cambiar tu contraseña temporal"}`; solo `/auth/cambiar-password`, `/auth/me` y `/auth/logout` funcionan.
- 401 sin sesión válida; 403 si el rol no corresponde (`require_docente` = docente|admin, `require_admin`, `require_estudiante`).

### Estudiante (solo rol estudiante; el student_id sale de la sesión, se ignora el del body/query)
- `POST /estudiante/inicio` → perfil. `POST /estudiante/intento` (y `POST /chatbot`, legacy) body `{puntaje, tiempo_respuesta?, errores?, tema?, materia?}` → feedback.
- `POST /chatbot/mensaje` `{mensaje}` → `{student_id, respuesta, fuente, historial_usado, contexto}`.
- `GET /estudiante/historial`, `GET /estudiante/estadisticas`: estudiante ve lo suyo; docente/admin deben mandar `?student_id=` (422 si falta, 404 si no existe).

### Docente / admin
- `GET /docente/estudiantes[?curso_id=]` → `[{student_id, nombre, usuario, cedula, correo, intentos, promedio}]` (estudiantes registrados;
  con `curso_id` solo los matriculados; curso ajeno = 403).
- `GET /docente/resumen-curso[?curso_id=]`, `GET /docente/alertas[?curso_id=]` (con `curso_id` se acotan a los matriculados; combinable con `student_ids`).
- `POST /docente/carga-masiva[?curso_id=]` (multipart `archivo`, .xlsx/.csv; reemplaza `/integraciones/carga-manual/upload`) y
  `GET /docente/carga-masiva/plantilla` (descarga el .xlsx). Con `curso_id`, las filas de estudiantes no matriculados en ese curso se reportan como error.
- Cursos (docente ve los suyos; admin todos; curso ajeno = 403, inexistente = 404). Curso → `{id, nombre, paralelo, periodo, codigo_inscripcion,
  activo, docente_id, docente, estudiantes, creado_en}`. Código: 6 caracteres mayúsculas/dígitos sin `0 O 1 I`.
  - `GET /docente/cursos[?incluir_archivados=true]`, `POST /docente/cursos` (201) `{nombre, paralelo?, periodo?, docente_id? (solo admin)}`,
    `GET|PUT /docente/cursos/{id}` (PUT parcial; `docente_id` solo admin y debe ser docente/admin activo, si no 422), `DELETE` = archivar (`activo=false`).
  - `POST /docente/cursos/{id}/regenerar-codigo`, `GET /docente/cursos/{id}/estudiantes` (`[{student_id, nombre, usuario, cedula, correo, intentos, promedio, fecha_matricula}]`),
    `DELETE /docente/cursos/{id}/estudiantes/{student_id}` (solo quita la matrícula).
  - Carga de estudiantes: `GET /docente/cursos/{id}/estudiantes/plantilla` (.xlsx) y `POST /docente/cursos/{id}/estudiantes/carga` (multipart `archivo`, .xlsx o .csv,
    máx. 500 filas / 2 MB; curso archivado = 409). Columnas `cedula, nombres, apellidos, correo, usuario` (ver README). Respuesta
    `{total_filas, creados, matriculados_existentes, ya_matriculados, errores:[{fila, cedula, motivo}], credenciales_id|null}` (`fila` = número de fila del archivo;
    la 1 es el encabezado). Reglas: cédula ecuatoriana válida (10 dígitos, provincia 01-24 o 30, 3.er dígito < 6, módulo 10; si llegó como número de 9 dígitos se restaura el 0);
    cédula repetida en el archivo = error en la repetida; cédula de un estudiante existente = solo se matricula (de otra cuenta que no es estudiante = error);
    `usuario` opcional (`[a-z0-9._-]` 3-30, inválido = error; ocupado o vacío = se genera inicial+apellido sin tildes con sufijo numérico). Éxito parcial: las filas válidas se
    confirman en UNA transacción. Cuentas nuevas: contraseña temporal de 8 caracteres legibles y `debe_cambiar_password = true`.
  - `GET /docente/cargas-estudiantes/{credenciales_id}/credenciales` → .xlsx (cedula, nombres, apellidos, usuario, contraseña temporal, curso). **Una sola descarga**, solo el docente
    que hizo la carga, vencen a los 30 min; después 404. Se guardan en memoria del proceso (`# ponytail:` en `estudiantes_carga.py`).
- Estudiante: `POST /estudiante/cursos/unirse {codigo}` → `{curso:{id,nombre,paralelo,periodo,docente}, ya_matriculado}` (idempotente; 404 código inexistente, 409 curso archivado);
  `GET /estudiante/cursos` → `[{id, nombre, paralelo, periodo, activo, docente, fecha_matricula}]`.
- Cuestionarios: `GET /docente/cuestionarios` (propios + ejemplos; admin todos), `POST` (201), `GET/PUT/DELETE /docente/cuestionarios/{id}`,
  `POST /docente/cuestionarios/{id}/duplicar` (201, título "Copia de …"). Payload `{titulo, descripcion?, materia?, preguntas:[{enunciado, opciones(2-4), correcta_index, tema?}]}`;
  PUT reemplaza la lista completa. Errores 422 con `detail` (string) en español. El de ejemplo (`es_ejemplo`) es de solo lectura (403 en PUT/DELETE, incluso admin);
  solo el autor o un admin modifican/borran; ver un cuestionario ajeno → 403. Se siembra al arrancar (idempotente).
- Historial de partidas (docente ve las suyas, admin todas; ajena = 404):
  `GET /docente/juegos[?curso_id=]` → `[{pin, titulo, creado_en, terminado_en, estado, participantes, invitados, promedio_aciertos_pct, curso}]` (nuevas primero;
  `curso` = `{id, nombre, paralelo}` o `null`);
  `GET /docente/juegos/{pin}` → `{juego (incluye curso), ranking:[{posicion, apodo, nombre, usuario, es_invitado, puntaje, aciertos, total}], preguntas:[{index, enunciado, opciones, correcta_index, distribucion, pct_aciertos}]}`;
  `GET /docente/juegos/{pin}/exportar` → `.xlsx` (hojas Ranking y Preguntas, `Content-Disposition: attachment`).
- Admin: `/admin/docentes` (lista solo docentes/admin), `/admin/config/llm`, `/admin/palabras-prohibidas`.

### Integraciones (admin, apagadas por defecto)
- Bandera por plataforma en `AppConfig` (`integracion_kahoot_habilitada`, `integracion_quizizz_habilitada`, `integracion_classcraft_habilitada`; ausente = apagada).
- `GET /admin/integraciones` → `[{plataforma, nombre, habilitada, requiere_plan_pago: true, nota, endpoint, formato_payload}]`;
  `PUT /admin/integraciones/{plataforma} {habilitada}` (404 si no existe).
- Tokens: `POST /admin/integraciones/tokens {label, ttl_horas}` (devuelve el token una sola vez), `GET` (sin valores), `PATCH /admin/integraciones/tokens/{id} {revocado}`.
  Los webhooks usan el header `X-Role-Token: <token>`.
- Webhooks: `POST /integraciones/kahoot/webhook`, `/integraciones/quizizz/webhook`, `/integraciones/classcraft/resultado`. Orden de chequeo: plataforma deshabilitada →
  `403 {"detail": "La integración con Kahoot está deshabilitada"}` (antes del token) → token (401) → payload (422). El estudiante se identifica con `usuario` o `cedula`
  (al menos uno; desconocido o no estudiante = 422). Kahoot/Quizizz: `{usuario|cedula, score 0-100, materia?, tema?, time_spent?, errors?, event_id?}` (+ `correct_answers`/`incorrect_answers` o `quiz_id`);
  Classcraft: `{usuario|cedula, score, topic, event_id?}`. Crean el intento por el pipeline común con `origen = "kahoot"|"quizizz"|"classcraft"`; con `event_id` son idempotentes
  (`external_event_id = "<plataforma>:<event_id>"`; mismo id con otros datos = 409). Respuesta: feedback + `{plataforma, origen, student_id, usuario}`.
- Honestidad: la API de resultados de Kahoot requiere un plan Enterprise de pago y funciona consultando con OAuth2 (no hay webhook propio); para Quizizz/Classcraft el acceso a su API
  depende del plan y no está verificado aquí. Estas rutas son una **interfaz receptora preparada**: un servicio intermedio debe obtener los resultados y reenviarlos con el token.
  El viejo `INTEGRACION_PLATAFORMAS.py` (guía con afirmaciones desactualizadas) no se restauró: su contenido útil quedó en `GET /admin/integraciones`.

### Juego en vivo
REST:
- `POST /juegos` (docente/admin) `{cuestionario_id (obligatorio), tiempo_por_pregunta 5..120 (def. 20), permitir_invitados (def. false), curso_id?}` → `{pin, link}`.
  Congela una copia de las preguntas en la partida (editar/borrar el cuestionario después no la cambia). 404 si no existe, 403 si no es visible para el docente.
  `curso_id` debe ser un curso propio (admin: cualquiera; 403/404) y activo (409); con él solo entran estudiantes matriculados.
- `GET /juegos/{pin}` (público) → `{existe, estado, jugadores_conectados, titulo, permitir_invitados, curso_nombre}`.

`WS /ws/juegos/{pin}/host?token=<sesión docente/admin dueño>`: igual que antes (`estado`, `siguiente_pregunta`, `terminar`, `jugador_unido`,
`jugador_salio`, `jugadores`, `jugador_respondio`, `ranking`, `pregunta`; gracia de 120 s si el host cae).

`WS /ws/juegos/{pin}/jugador`:
- Primer mensaje `{apodo, token?, jugador_token?}`. `token` = sesión de **estudiante** → jugador identificado (ligado a su cuenta). Sin `token`:
  solo si la partida permite invitados; si no, `{"tipo":"error","mensaje":"Esta partida requiere iniciar sesión"}` y cierre 1008.
  Un `token` inválido o de docente/admin nunca entra como invitado (error y cierre). Sin `apodo`, un identificado usa su nombre (máx. 20).
- Una conexión por estudiante y partida: una segunda simultánea recibe "Ya estás conectado a esta partida desde otro dispositivo o pestaña".
  `jugador_token` (de `bienvenida`) reengancha el mismo slot; un estudiante desconectado que vuelve sin él recupera su lugar.
- Partida de un curso: un estudiante no matriculado recibe `{"tipo":"error","mensaje":"No estás matriculado en este curso"}` (cierre 1008); los invitados siguen regidos solo por `permitir_invitados`.
- Apodos: únicos por partida (sin distinguir mayúsculas), máx. 20, palabras prohibidas. Se eliminaron `student_id`/`device_key`.
- Mensajes `bienvenida`, `estado`, `pregunta`, `responder`, `ranking` sin cambios. El `ranking` final suma `resultados_guardados: N`
  (intentos cargados a estudiantes identificados; invitados no generan intento).

Persistencia (al terminar la partida, también de desconectados e invitados): `participaciones_juego` (puntaje, aciertos, total_preguntas, posicion, es_invitado)
y `respuestas_juego` (pregunta_index, opcion_index, correcta, tiempo_respuesta_ms). Carga automática por el MISMO pipeline de `/estudiante/intento`
(puntos, racha, insignias, analítica): `puntaje = round(100*aciertos/total)` con `total` = preguntas que se llegaron a abrir, `tema/materia` = materia del
cuestionario (o su título), `errores` = temas (o enunciados) de las falladas/sin responder, `tiempo_respuesta` = promedio en segundos,
`origen = "juego_en_vivo"`, `external_event_id = "juego:<pin>:<student_id>"` (idempotente).

### Modelo de datos y migración
- Tablas nuevas (se crean con `create_all`): `cuestionarios`, `preguntas_cuestionario`, `participaciones_juego`, `respuestas_juego`, `cursos`, `matriculas`
  (única por `curso_id + student_id`; `student_id` = `est-<usuario>`, como en el resto del progreso). `integration_tokens` vuelve a tener modelo.
- Columnas nuevas en tablas existentes, agregadas por migraciones idempotentes en `models.py` (`ALTER TABLE ... ADD COLUMN` solo si falta; SQLite y PostgreSQL):
  `game_sessions` (docente_id, cuestionario_id, titulo, materia, preguntas_json, tiempo_por_pregunta, permitir_invitados, iniciado_en, terminado_en, curso_id),
  `attempt_history.origen` y `account_users` (cedula, correo, debe_cambiar_password; la unicidad de `cedula` es un índice único `ix_account_users_cedula`
  creado con `CREATE UNIQUE INDEX IF NOT EXISTS`, porque SQLite no permite `ADD COLUMN ... UNIQUE`; varios NULL conviven).
  `student_profiles.device_key_hash` queda en la BD sin uso. Las partidas anteriores (sin snapshot) no aparecen en el historial.
- El PIN ya no se reutiliza nunca (es la clave del historial).
- Límite conocido (`# ponytail:` en `main.py`): el estado en vivo de las salas está en memoria de un solo proceso; las respuestas se guardan al terminar la partida.

## Cómo correr el proyecto

```bash
python -m pytest tests/ -q -p no:warnings   # ~170 tests, ~40 s (SQLite en memoria)

cd frontend && npm install && npm run build  # genera frontend/dist
uvicorn main:app --port 8000                 # http://127.0.0.1:8000
# desarrollo del frontend: backend en :8000 + `npm run dev` -> http://localhost:5173
```

Credenciales admin por defecto: `admin` / `changeme123` (`ADMIN_SEED_USERNAME` / `ADMIN_SEED_PASSWORD`) — **cambiarlas antes de mostrar el proyecto**.

## Frontend (`frontend/src`, React + Vite + Tailwind, sin router)

Sesión única `{token, role, username, nombre, student_id, debe_cambiar_password}` (`api.js` + hook `useSesion` en `hooks.js`, guardada en `localStorage.authSession`,
validada con `/auth/me` al cargar; 401 → se descarta). Sin `student_id`/`device_key` en ninguna petición (solo `?student_id=` de docente/admin).

Pantallas:
- Con `debe_cambiar_password`, antes que cualquier otra pantalla (cualquier rol): `PasswordForzada` (`CambiarPassword.jsx`); al terminar se actualiza la sesión guardada.
  Todos los roles tienen "Cambiar contraseña" en la barra lateral (`PanelCambiarPassword`).
- Sin sesión, `/`: `Landing` (wordmark, propósito, `PinJoin` → `/juego/<PIN>`, `AuthCard` con "Iniciar sesión" / "Crear cuenta de estudiante" + "Código de curso (opcional)").
- `/juego/<pin>` (`JuegoJugador`): título y `curso_nombre` de la partida (el error "No estás matriculado…" se muestra con enlace a Mis cursos); estudiante con sesión → solo apodo (envía `token`); sin sesión → `AuthCard` +
  "Entrar como invitado" solo si `permitir_invitados`; final con "Tu resultado se guardó" y enlace `/?tab=progreso`.
- Estudiante: Chat (`ChatTab`), Mi progreso (`EstudianteTab` + `ProgresoPanel` + intento manual), Mis cursos (`MisCursosTab`: lista + "Unirme con código"), Unirse a un juego (`UnirseTab`).
- Docente: Panel (`DocenteTab`: resumen, alertas, estudiantes registrados → `ProgresoPanel` por `?student_id=`; filtro por curso), Cursos (`CursosTab`: lista/crear/editar/archivar con confirmación inline;
  detalle con código grande + regenerar, estudiantes (quitar, ver progreso) y `CargaEstudiantes`: plantilla, arrastrar/subir .xlsx/.csv, resultado, error por fila y descarga única de credenciales), Cuestionarios (`CuestionariosTab`:
  lista, editor con validación espejo, duplicar/eliminar con confirmación inline, guarda contra cambios sin guardar), Juego en vivo
  (`JuegoEnVivoTab`: cuestionario + curso opcional + tiempo + invitados; consola host; "N resultados guardados" + "Ver en historial"), Historial de juegos
  (`HistorialJuegosTab`: lista con filtro y columna de curso, detalle, barras por opción, exportar .xlsx vía fetch+Bearer), Carga masiva de resultados (`CargaMasivaTab`, curso opcional).
- Selector de curso compartido: `CursoSelect.jsx` (`useCursoFiltro`; recuerda el último curso en `localStorage.cursoSeleccionado`).
- Admin: lo del docente (ve la columna docente y puede asignarlo al crear/editar un curso) + Administración (`AdminTab`: docentes, LLM, palabras prohibidas,
  Integraciones = `IntegracionesPanel`: interruptor por plataforma (`ui/Switch`), endpoint copiable, payload, tokens: generar/listar/revocar).
- Sidebar por rol (`Sidebar.jsx`, `tabsParaRol`): estudiante Chat, Mi progreso, Mis cursos, Unirse; docente Panel, Cursos, Cuestionarios, Juego en vivo, Historial, Carga masiva (+ Administración para admin). Eliminados: `QuizPlayer`, `IntegracionesTab`, `InfoTooltip`, `data/preguntasQuiz.js`.

## Pendiente / observaciones

- `PATCH /admin/integraciones/tokens/{id}`: la revocación es definitiva; `{"revocado": false}` responde 422 ("crea uno nuevo"). El frontend solo ofrece "Revocar".
- Lista completa de pendientes y problemas conocidos: `PENDIENTES.md`.
- `Content-Disposition` ya está expuesto por CORS (`expose_headers`).
- Backend: `/estudiante/estadisticas` (`ultimos_intentos`) no expone `origen` (`juego_en_vivo`), así que el frontend no puede etiquetarlo.
- Humo cursos/carga de estudiantes/cambio de clave/integraciones (HTTP) verificado contra una copia de `students.db` (plantilla, carga 3 + 1 error, credenciales una sola vez, 403 hasta cambiar clave, webhook Kahoot).
- Humo E2E (HTTP + WS) verificado contra una copia de `students.db` (admin → docente → cuestionario → 2 estudiantes → partida sin invitados →
  invitado rechazado → historial/exportación/progreso del estudiante).

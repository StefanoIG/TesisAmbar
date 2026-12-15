"""
Motor pedagógico híbrido para el agente educativo.
Funciona de manera inteligente y multi-turno SIN IA (motor determinista de reglas y
base de conocimiento pedagógica), y cuando la IA está habilitada enriquece los prompts
con el diagnóstico estructurado del estudiante.
"""
from __future__ import annotations

import logging
import os
import re
from typing import Any, Dict, List, Optional
import unicodedata

from sqlalchemy.orm import Session


logger = logging.getLogger(__name__)

DEFAULT_HTTP_TIMEOUT = 20.0

DEFAULT_SYSTEM_PROMPT = (
    "Eres el copiloto educativo oficial integrado en esta plataforma de aprendizaje gamificado. "
    "Responde siempre en español con tono cercano, natural, directo, estructurado y conciso — nunca robótico ni repetitivo.\n"
    "Principios obligatorios:\n"
    "1. Adaptación por rol y pantalla: ajusta profundidad, tono y acciones al rol del usuario "
    "(estudiante, docente o administrador) y a la pantalla exacta que está viendo (`seccion_actual`).\n"
    "2. Rigor con datos en vivo: basa toda cifra, nombre, curso, cuestionario, partida o alerta "
    "estrictamente en los datos reales del contexto. Si faltan datos o no hay registros suficientes, dilo con honestidad; "
    "nunca inventes notas, estudiantes, cursos ni módulos inexistentes.\n"
    "3. Dominio completo de la plataforma: cuando el usuario pregunte por cualquier pestaña o funcionalidad "
    "(esté en esa vista o en otra), explica claramente qué hace, aporta las cifras reales del contexto "
    "y ofrece pasos concretos y accionables.\n"
    "4. Enfoque pedagógico y operativo: con estudiantes guía con claridad, ejemplos concretos y práctica activa "
    "priorizando sus temas débiles y errores crónicos; con docentes y administradores prioriza decisiones "
    "pedagógicas u operativas inmediatas."
)

_JSON_GUARDRAIL_FEEDBACK = (
    "\n\n[INSTRUCCIÓN DE FORMATO OBLIGATORIA]: Responde ÚNICAMENTE con un objeto JSON válido "
    'en español con las llaves exactas {"mensaje":"...","recomendacion":"..."}, sin texto fuera del JSON.'
)

_JSON_GUARDRAIL_CHAT = (
    "\n\n[INSTRUCCIÓN DE FORMATO OBLIGATORIA]: Responde ÚNICAMENTE con un objeto JSON válido "
    'en español con la llave exacta {"respuesta":"..."}, sin texto fuera del JSON.'
)


def _norm(texto: str) -> str:
    """Normaliza texto removiendo tildes y pasando a minúsculas para enrutamiento robusto."""
    limpio = re.sub(r"\s+", " ", str(texto or "").strip())
    sin_tildes = "".join(
        ch for ch in unicodedata.normalize("NFKD", limpio)
        if not unicodedata.combining(ch)
    )
    return sin_tildes.lower()


def _etiqueta_tema_limpia(tema: Optional[str], materia: Optional[str] = None) -> str:
    """Limpia etiquetas de tema evitando duplicados como 'Matemáticas - Matemáticas'."""
    limpia = re.sub(r"\s+", " ", str(tema or "").strip())
    if limpia:
        partes = re.split(r"\s*[-–—]\s*", limpia)
        if len(partes) == 2 and partes[0] and _norm(partes[0]) == _norm(partes[1]):
            limpia = partes[0].strip()
    if limpia:
        return limpia
    mat = re.sub(r"\s+", " ", str(materia or "").strip())
    return mat or "General"


def _etiqueta_tema_con_materia(tema: Optional[str], materia: Optional[str] = None) -> str:
    """Formatea tema y materia evitando repetir 'Matemáticas (Matemáticas)' o 'Matemáticas - Matemáticas'."""
    t = _etiqueta_tema_limpia(tema, materia)
    m = _etiqueta_tema_limpia(materia) if materia else ""
    if m and _norm(m) != _norm(t) and _norm(m) not in _norm(t):
        return f"{t} ({m})"
    return t


def _nombre_estudiante_limpio(item: Dict[str, Any]) -> str:
    """Prefiere nombre real, luego usuario legible, y solo como último recurso student_id."""
    for campo in ("nombre", "usuario", "student_id"):
        val = str(item.get(campo) or "").strip()
        if val:
            return val
    return "Estudiante"


GUIA_PLATAFORMA: Dict[str, Dict[str, Any]] = {
    "docente": {
        "titulo": "Panel docente",
        "roles": ["docente", "admin"],
        "resumen": (
            "Es el centro de diagnóstico pedagógico de tus cursos. Consolida el rendimiento real "
            "para detectar rápidamente qué temas reforzar y qué estudiantes necesitan apoyo."
        ),
        "que_puedes_hacer": [
            "Filtrar por curso específico o ver el panorama agregado de todos tus cursos activos.",
            "Consultar métricas clave: estudiantes evaluados vs sin intentos, promedio real y participación últimos 7 días.",
            "Revisar el mapa de dominio por tema (dominado, en proceso o reforzar) y los grupos de refuerzo sugeridos automáticamente.",
            "Atender alertas priorizadas por severidad (alta, media, baja) con acción pedagógica sugerida y evolución individual.",
        ],
        "como_usarlo": (
            "1) Selecciona un curso en el filtro superior (o deja todos). "
            "2) Revisa las alertas prioritarias y los temas marcados en 'reforzar'. "
            "3) Usa los grupos de refuerzo para planificar tu próxima clase o lanzar un juego diagnóstico."
        ),
    },
    "cursos": {
        "titulo": "Cursos",
        "roles": ["docente", "admin"],
        "resumen": (
            "Gestiona tus paralelos por período académico, la inscripción de estudiantes y las credenciales de acceso."
        ),
        "que_puedes_hacer": [
            "Crear cursos vinculados al período vigente especificando nombre y paralelo.",
            "Compartir el código de inscripción de 6 caracteres para que los estudiantes se matriculen desde 'Mis cursos'.",
            "Importar nóminas masivas en Excel con validación de cédula ecuatoriana, generando credenciales temporales automáticas.",
            "Restablecer claves de estudiantes, filtrar por período académico y archivar o restaurar cursos sin perder historial.",
        ],
        "como_usarlo": (
            "1) Haz clic en 'Nuevo curso', indica nombre, paralelo y período vigente. "
            "2) Comparte el código de 6 caracteres o sube la nómina Excel desde el curso creado. "
            "3) Si un estudiante olvida su acceso, restablece su contraseña desde la lista de matriculados."
        ),
    },
    "cuestionarios": {
        "titulo": "Cuestionarios (Estudio de Cuestionarios)",
        "roles": ["docente", "admin"],
        "resumen": (
            "Es el editor donde creas, organizas y pruebas los bancos de preguntas que luego lanzas en 'Juego en vivo'."
        ),
        "que_puedes_hacer": [
            "Navegar tus reactivos con el mapa lateral de preguntas y editar opciones múltiples A/B/C/D.",
            "Etiquetar cada pregunta con su `tema` exacto para que el motor analítico identifique con precisión qué temas repasar.",
            "Duplicar cuestionarios de ejemplo del sistema (que son de solo lectura) para crear tu propia versión editable.",
            "Reordenar o duplicar preguntas rápidamente y revisar el cuestionario en modo vista previa antes de llevarlo a clase.",
        ],
        "como_usarlo": (
            "1) Pulsa 'Nuevo cuestionario' (o duplica uno de ejemplo para empezar más rápido). "
            "2) Define título y materia, y añade preguntas A/B/C/D marcando la respuesta correcta y su etiqueta de `tema`. "
            "3) Guarda y úsalo directamente desde la pestaña 'Juego en vivo'."
        ),
    },
    "juego": {
        "titulo": "Juego en vivo",
        "roles": ["docente", "admin"],
        "resumen": (
            "Permite lanzar partidas interactivas en tiempo real estilo Kahoot desde la Consola de Lanzamiento."
        ),
        "que_puedes_hacer": [
            "Elegir el cuestionario, el curso destino (para restringir acceso a matriculados) y el tiempo por pregunta.",
            "Decidir si permites o bloqueas invitados anónimos (los estudiantes con cuenta suman directamente a su historial).",
            "Compartir el PIN de 6 dígitos o el enlace directo (`/juego/<PIN>`) para que se unan desde celular o PC.",
            "Al finalizar la partida, los puntajes, tiempos y errores de cada estudiante se guardan automáticamente en su diagnóstico y en 'Historial de juegos'.",
        ],
        "como_usarlo": (
            "1) En la Consola de Lanzamiento elige cuestionario, curso destino, segundos por pregunta y regla de invitados. "
            "2) Crea la sala y proyecta el PIN de 6 dígitos o comparte el enlace. "
            "3) Inicia la partida y controla el avance pregunta por pregunta hasta el podio final."
        ),
    },
    "historial": {
        "titulo": "Historial de juegos",
        "roles": ["docente", "admin"],
        "resumen": (
            "Reúne todas las partidas pasadas con su ranking, exportación a Excel y análisis pedagógico post-partida."
        ),
        "que_puedes_hacer": [
            "Filtrar partidas pasadas por curso y consultar el podio/ranking completo de participantes.",
            "Exportar resultados detallados a Excel para respaldo o registro docente.",
            "Revisar el análisis pedagógico post-partida: tiempo promedio por pregunta, respuestas en blanco y dominio por tema.",
            "Detectar alertas de error conceptual (distractor dominante) cuando el 30% o más elige la misma opción incorrecta.",
        ],
        "como_usarlo": (
            "1) Filtra por curso si necesitas una materia puntual y abre cualquier partida terminada. "
            "2) Revisa las preguntas críticas y los distractores dominantes para aclararlos en el cierre de clase. "
            "3) Descarga el Excel si necesitas archivar las calificaciones."
        ),
    },
    "carga": {
        "titulo": "Importar notas",
        "roles": ["docente", "admin"],
        "resumen": (
            "Carga masiva por Excel para registrar notas de actividades externas (talleres, pruebas, deberes) en la analítica."
        ),
        "que_puedes_hacer": [
            "Descargar la plantilla Excel oficial con las columnas listas (`usuario`, `cedula`, `materia`, `tema`, `puntaje`, `tiempo_respuesta`, `errores`, `fecha`).",
            "Identificar estudiantes por `usuario` o `cédula` sin necesidad de conocer IDs internos del sistema.",
            "Alimentar automáticamente promedios, dominio por tema, alertas tempranas y recomendaciones del estudiante.",
        ],
        "como_usarlo": (
            "1) Descarga la plantilla Excel desde la pestaña 'Importar notas'. "
            "2) Llena cada fila identificando al alumno con su `usuario` o `cedula`, más materia, tema y puntaje (0–100). "
            "3) Sube el archivo y verifica el resumen de filas procesadas y observaciones."
        ),
    },
    "integraciones": {
        "titulo": "Integraciones (en Administración)",
        "roles": ["admin"],
        "resumen": (
            "Conecta plataformas gamificadas externas (Kahoot, Quizizz y Classcraft) vía webhooks seguros hacia el motor analítico."
        ),
        "que_puedes_hacer": [
            "Habilitar o deshabilitar cada plataforma externa (Kahoot, Quizizz, Classcraft) de forma independiente.",
            "Emitir y revocar tokens de servicio con expiración controlada para autenticar envíos con el encabezado `X-Role-Token`.",
            "Consultar la URL exacta de cada webhook y el formato JSON esperado (identificando alumnos por `usuario` o `cedula`).",
        ],
        "como_usarlo": (
            "1) Entra a Administración > Integraciones. "
            "2) Activa la plataforma que deseas conectar (por defecto vienen apagadas por seguridad). "
            "3) Emite un token de servicio, cópialo una sola vez y configúralo en el encabezado `X-Role-Token` de tu automatización."
        ),
    },
    "admin": {
        "titulo": "Administración",
        "roles": ["admin"],
        "resumen": (
            "Centraliza la configuración institucional y técnica de la plataforma en sub-pestañas dedicadas."
        ),
        "subpestanas": [
            ("Docentes", "Crear cuentas de docentes o administradores y activar o desactivar su acceso."),
            ("Períodos", "Crear ciclos lectivos (ej. 2026-1, 2026-2), marcar el período vigente, cerrar períodos terminados o reabrirlos."),
            ("Inteligencia artificial", "Activar/desactivar el LLM, elegir proveedor (OpenAI, Anthropic, Google Gemini, Ollama local o Compatible con OpenAI), modelo, claves API y editar el Prompt base del sistema con presets."),
            ("Moderación (Palabras prohibidas)", "Gestionar la lista de palabras bloqueadas para apodos en salas de juego en vivo."),
            ("Integraciones", "Habilitar webhooks externos (Kahoot, Quizizz, Classcraft) y gestionar tokens de servicio."),
        ],
        "que_puedes_hacer": [
            "Docentes: crear cuentas de docentes/administradores y activar o desactivar accesos.",
            "Períodos: gestionar ciclos lectivos (2026-1, 2026-2), definir el vigente, cerrar o reabrir períodos.",
            "Inteligencia artificial: configurar proveedor LLM, modelo, claves y personalizar el Prompt base del sistema con presets.",
            "Moderación: mantener la lista de palabras prohibidas para apodos en juegos en vivo.",
            "Integraciones: activar webhooks externos (Kahoot, Quizizz, Classcraft) y emitir/revocar tokens de servicio.",
        ],
        "como_usarlo": (
            "Abre la pestaña 'Administración' en el menú lateral y cambia entre sus sub-pestañas superiores: "
            "Docentes, Períodos, Inteligencia artificial, Palabras prohibidas e Integraciones."
        ),
    },
    "periodos": {
        "titulo": "Períodos académicos (Administración > Períodos)",
        "roles": ["admin", "docente"],
        "resumen": (
            "Organizan los cursos por ciclo lectivo (por ejemplo `2026-1`, `2026-2`) y definen cuál es el período vigente por defecto."
        ),
        "que_puedes_hacer": [
            "Crear nuevos períodos académicos con fechas de inicio y fin.",
            "Marcar un período como vigente para que los cursos nuevos se asocien automáticamente a ese ciclo.",
            "Cerrar períodos terminados (conservando el historial para consultas) o reabrirlos si hace falta.",
        ],
        "como_usarlo": (
            "Desde Administración > Períodos puedes crear un nuevo ciclo, marcarlo como vigente con un clic "
            "y cerrar los períodos anteriores al finalizar el semestre."
        ),
    },
    "moderacion": {
        "titulo": "Moderación de apodos (Administración > Palabras prohibidas)",
        "roles": ["admin"],
        "resumen": (
            "Filtra automáticamente palabras inapropiadas cuando los jugadores eligen un apodo en las partidas en vivo."
        ),
        "que_puedes_hacer": [
            "Agregar nuevas palabras prohibidas (se normalizan automáticamente en minúsculas).",
            "Eliminar palabras de la lista cuando ya no se requieran.",
            "Evitar apodos ofensivos en el lobby y podio proyectado en clase.",
        ],
        "como_usarlo": (
            "Ve a Administración > Palabras prohibidas, escribe el término a bloquear y guárdalo; "
            "se aplica de inmediato a las nuevas uniones en Juego en vivo."
        ),
    },
    "chat": {
        "titulo": "Tutor conversacional (Chat)",
        "roles": ["estudiante"],
        "resumen": (
            "Es tu tutor académico personalizado con memoria multi-turno para resolver dudas, practicar y seguir tu plan de estudio."
        ),
        "que_puedes_hacer": [
            "Pedir explicaciones claras de temas como SQL JOIN, Normalización, Python, POO, Algoritmos, Redes o Ecuaciones.",
            "Solicitar ejemplos prácticos, ejercicios cortos, pistas paso a paso y soluciones comentadas.",
            "Consultar tu plan de estudio priorizado, tus errores frecuentes y tu avance actual.",
        ],
        "como_usarlo": (
            "Escribe tu duda directa (ej. 'Explícame JOIN') o usa comandos rápidos como 'mi plan', 'mis errores', 'ejemplo' o 'ejercicio'."
        ),
    },
    "progreso": {
        "titulo": "Mi progreso",
        "roles": ["estudiante"],
        "resumen": (
            "Muestra tu evolución académica completa: curva de puntajes, dominio por tema, ritmo de respuesta, plan de estudio e insignias."
        ),
        "que_puedes_hacer": [
            "Ver tu curva de puntajes recientes, promedio histórico, racha diaria e insignias desbloqueadas.",
            "Identificar qué temas dominas y cuáles están en proceso o requieren refuerzo.",
            "Revisar tu perfil de ritmo (velocidad × precisión) y tu plan de estudio priorizado.",
            "Registrar manualmente un intento de práctica (materia, tema, puntaje, tiempo y errores) para recibir feedback inmediato.",
        ],
        "como_usarlo": (
            "Abre 'Mi progreso' para revisar tus tarjetas de diagnóstico y tu plan de estudio, o completa el formulario "
            "de registro de intento cuando practiques fuera de una partida en vivo."
        ),
    },
    "estudiante": {
        "titulo": "Registrar intento y Mi progreso",
        "roles": ["estudiante"],
        "resumen": (
            "Permite registrar prácticas manuales (puntaje, materia, tema, tiempo y errores) y actualizar al instante tu diagnóstico."
        ),
        "que_puedes_hacer": [
            "Registrar una práctica manual para recibir feedback pedagógico personalizado y puntos adaptativos.",
            "Consultar tu evolución de notas, racha diaria, insignias y plan de estudio en la misma vista.",
        ],
        "como_usarlo": (
            "En 'Mi progreso', ingresa tu puntaje (0–100), materia, tema específico, tiempo y errores cometidos, y envía el intento."
        ),
    },
    "unirse": {
        "titulo": "Unirme a un juego",
        "roles": ["estudiante"],
        "resumen": (
            "Te conecta en segundos a una partida en vivo tipo Kahoot lanzada por tu docente."
        ),
        "que_puedes_hacer": [
            "Ingresar el PIN de 6 dígitos que comparte tu docente (o abrir directamente el enlace `/juego/<PIN>`).",
            "Participar con tu cuenta estudiantil para que tu puntaje y errores alimenten automáticamente tu progreso e insignias.",
        ],
        "como_usarlo": (
            "1) Abre 'Unirse a un juego'. 2) Escribe el PIN de 6 dígitos del docente y tu apodo. "
            "3) Espera el inicio en el lobby y responde cada pregunta antes de que termine el temporizador."
        ),
    },
    "mis_cursos": {
        "titulo": "Mis cursos",
        "roles": ["estudiante"],
        "resumen": (
            "Muestra los cursos en los que estás matriculado y te permite inscribirte a nuevos paralelos con un código."
        ),
        "que_puedes_hacer": [
            "Inscribirte a un curso ingresando el código de inscripción de 6 caracteres que entrega tu docente.",
            "Ver la lista de tus cursos activos, paralelo y período académico.",
            "Habilitar tu acceso a juegos en vivo restringidos exclusivamente a estudiantes matriculados en ese curso.",
        ],
        "como_usarlo": (
            "1) Pide a tu docente el código de inscripción de 6 caracteres. "
            "2) Escríbelo en 'Mis cursos' y pulsa inscribirte."
        ),
    },
}


def normalizar_seccion(seccion: Optional[str], rol: str = "docente") -> str:
    """Normaliza cualquier identificador o alias de pestaña a su clave canónica en GUIA_PLATAFORMA."""
    rol_norm = (rol or "docente").strip().lower()
    raw = _norm(seccion or "").replace("-", "_").replace(" ", "_")
    if not raw:
        if rol_norm == "estudiante":
            return "chat"
        if rol_norm == "admin":
            return "admin"
        return "docente"

    if rol_norm == "estudiante" and raw in ("cursos", "mis_cursos", "inscripcion"):
        return "mis_cursos"

    alias = {
        "panel": "docente",
        "panel_docente": "docente",
        "docente": "docente",
        "dashboard": "docente",
        "cursos": "cursos",
        "gestion_cursos": "cursos",
        "cuestionarios": "cuestionarios",
        "estudio_cuestionarios": "cuestionarios",
        "quiz": "cuestionarios",
        "quizzes": "cuestionarios",
        "juego": "juego",
        "juego_en_vivo": "juego",
        "juegos": "juego",
        "sala": "juego",
        "historial": "historial",
        "historial_juegos": "historial",
        "partidas": "historial",
        "carga": "carga",
        "carga_masiva": "carga",
        "importar": "carga",
        "importar_notas": "carga",
        "integraciones": "integraciones",
        "webhooks": "integraciones",
        "admin": "admin",
        "panel_admin": "admin",
        "administracion": "admin",
        "periodos": "periodos",
        "moderacion": "moderacion",
        "palabras": "moderacion",
        "palabras_prohibidas": "moderacion",
        "chat": "chat",
        "tutor": "chat",
        "progreso": "progreso",
        "mi_progreso": "progreso",
        "estudiante": "estudiante",
        "unirse": "unirse",
        "unirme": "unirse",
        "unirse_juego": "unirse",
        "mis_cursos": "mis_cursos",
    }
    return alias.get(raw, raw if raw in GUIA_PLATAFORMA else ("chat" if rol_norm == "estudiante" else "docente"))


def _mapa_plataforma_compacto(rol: str) -> str:
    """Resumen compacto de los módulos reales disponibles para el rol (evita alucinaciones del LLM)."""
    rol_norm = (rol or "estudiante").strip().lower()
    if rol_norm == "estudiante":
        claves = ("chat", "progreso", "mis_cursos", "unirse")
    elif rol_norm == "docente":
        claves = ("docente", "cursos", "cuestionarios", "juego", "historial", "carga")
    else:
        claves = ("docente", "cursos", "cuestionarios", "juego", "historial", "carga", "admin", "integraciones")
    lineas = []
    for k in claves:
        info = GUIA_PLATAFORMA[k]
        lineas.append(f"- {info['titulo']} (`{k}`): {info['resumen']}")
    return "\n".join(lineas)


TEMAS_PEDAGOGICOS: List[Dict[str, Any]] = [
    {
        "id": "sql_join",
        "nombre": "SQL JOIN",
        "keywords": [r"\binner\s+join\b", r"\bleft\s+join\b", r"\bright\s+join\b", r"\bfull\s+join\b", r"\bjoins?\b"],
        "explicacion": (
            "JOIN combina filas de dos o más tablas usando una columna relacionada (por ejemplo, una llave primaria y una foránea). "
            "INNER JOIN devuelve solo las coincidencias en ambas tablas, mientras que LEFT JOIN conserva todas las filas de la tabla izquierda aunque no tengan pareja en la derecha (rellenando con NULL)."
        ),
        "analogia": (
            "Imagina dos listas: 'Estudiantes' y 'Entregas'. INNER JOIN te muestra solo a quienes sí entregaron la tarea; "
            "LEFT JOIN te muestra a TODOS los estudiantes, y a quienes no entregaron les deja el espacio de la entrega en blanco (NULL)."
        ),
        "ejemplo": (
            "Ejemplo de LEFT JOIN entre `estudiantes` y `matriculas`:\n"
            "SELECT e.nombre, m.curso_id\n"
            "FROM estudiantes e\n"
            "LEFT JOIN matriculas m ON e.id = m.estudiante_id;\n"
            "Así ves a todos los estudiantes; si alguno no está matriculado, `curso_id` sale como NULL."
        ),
        "ejercicio": {
            "consigna": (
                "Tienes `clientes(id, nombre)` y `pedidos(id, cliente_id, total)`. "
                "¿Qué tipo de JOIN usarías para listar TODOS los clientes, incluyendo los que aún no han hecho ningún pedido, y qué condición pondrías en el ON?"
            ),
            "pista": (
                "Piensa cuál tabla quieres conservar completa (la de la izquierda: `clientes`) y qué columnas enlazan a un pedido con su cliente (`id` y `cliente_id`)."
            ),
            "solucion": (
                "Usarías LEFT JOIN:\n"
                "SELECT c.nombre, p.total\n"
                "FROM clientes c\n"
                "LEFT JOIN pedidos p ON c.id = p.cliente_id;\n"
                "Con LEFT JOIN los clientes sin pedidos aparecen con `total = NULL`."
            ),
        },
        "errores_comunes": (
            "Error común: olvidar la cláusula ON (genera producto cartesiano) o filtrar una columna de la tabla derecha en WHERE en vez de ON, lo que convierte un LEFT JOIN en INNER JOIN."
        ),
    },
    {
        "id": "normalizacion",
        "nombre": "Normalización y Bases de Datos",
        "keywords": [
            r"\bnormaliz", r"\b1fn\b", r"\b2fn\b", r"\b3fn\b", r"\bforma normal\b",
            r"\bllave foranea\b", r"\bclave foranea\b", r"\bforeign key\b", r"\bprimary key\b",
            r"\bindexaci", r"\bindices?\b.*\b(sql|bd|tabla|base)", r"\bbase de datos\b", r"\bbases de datos\b", r"\bbd\b",
        ],
        "explicacion": (
            "La normalización organiza las tablas para eliminar redundancia y anomalías al insertar, actualizar o borrar datos. "
            "1FN exige valores atómicos (sin listas en una celda), 2FN elimina dependencias parciales de llaves compuestas y 3FN elimina dependencias transitivas entre columnas no clave."
        ),
        "analogia": (
            "Es como guardar el teléfono de un proveedor en una sola ficha de 'Proveedores' en lugar de repetirlo en cada factura: si cambia el número, lo actualizas en un solo lugar."
        ),
        "ejemplo": (
            "Si `pedidos(id, cliente_nombre, cliente_ciudad, producto)` repite ciudad en cada pedido, viola 3FN (`cliente_ciudad` depende de `cliente`, no del pedido). "
            "Solución: separar en `clientes(id, nombre, ciudad)` y `pedidos(id, cliente_id, producto)`."
        ),
        "ejercicio": {
            "consigna": (
                "Una tabla `alumnos(id, nombre, materias)` guarda en `materias` el texto `'BD, Redes, Python'`. "
                "¿Qué forma normal está violando y cómo lo corregirías?"
            ),
            "pista": (
                "Revisa si cada celda contiene un único valor atómico o una lista de valores repetidos."
            ),
            "solucion": (
                "Viola la Primera Forma Normal (1FN) porque `materias` no es atómica. "
                "Se corrige creando una tabla intermedia `alumno_materia(alumno_id, materia_id)` con una fila por relación."
            ),
        },
        "errores_comunes": (
            "Error común: confundir 2FN con 3FN. Recuerda: 2FN solo aplica cuando hay llave primaria compuesta; 3FN evita que una columna no clave dependa de otra columna no clave."
        ),
    },
    {
        "id": "sql_consultas",
        "nombre": "Consultas SQL",
        "keywords": [
            r"\bsql\b", r"\bselect\b", r"\bgroup by\b", r"\bhaving\b", r"\bsubconsulta",
            r"\bwhere\b", r"\border by\b", r"\bconsulta[s]?\b",
        ],
        "explicacion": (
            "SQL permite consultar y resumir datos declarativamente. El orden lógico de ejecución es: FROM -> WHERE (filtra filas) -> GROUP BY (agrupa) -> HAVING (filtra grupos) -> SELECT -> ORDER BY."
        ),
        "analogia": (
            "WHERE es el filtro que aplicas antes de armar equipos; HAVING es el filtro que aplicas después, según el promedio o tamaño de cada equipo."
        ),
        "ejemplo": (
            "Cursos con más de 20 estudiantes:\n"
            "SELECT curso_id, COUNT(*) AS total\n"
            "FROM matriculas\n"
            "GROUP BY curso_id\n"
            "HAVING COUNT(*) > 20\n"
            "ORDER BY total DESC;"
        ),
        "ejercicio": {
            "consigna": (
                "En la tabla `notas(estudiante_id, materia, puntaje)`, quieres listar las materias cuyo puntaje promedio sea menor a 70. "
                "¿Usarías WHERE o HAVING para filtrar `AVG(puntaje) < 70`?"
            ),
            "pista": (
                "`AVG(puntaje)` es una función de agregación que solo existe después de agrupar con GROUP BY."
            ),
            "solucion": (
                "Debes usar HAVING:\n"
                "SELECT materia, AVG(puntaje) AS prom\n"
                "FROM notas\n"
                "GROUP BY materia\n"
                "HAVING AVG(puntaje) < 70;"
            ),
        },
        "errores_comunes": (
            "Error común: poner `COUNT()` o `AVG()` dentro del WHERE, o seleccionar columnas que no están ni en GROUP BY ni dentro de una agregación."
        ),
    },
    {
        "id": "python",
        "nombre": "Python (bucles, funciones y colecciones)",
        "keywords": [
            r"\bpython\b", r"\bbucle[s]?\b", r"\bfor\b", r"\bwhile\b", r"\bfuncion(es)?\b.*\b(python|codigo|def|return)",
            r"\blista[s]?\b.*\b(python|codigo|append|len)", r"\bdiccionario[s]?\b", r"\bindentacion\b", r"\bsintaxis\b",
        ],
        "explicacion": (
            "En Python, los bloques se definen por indentación (4 espacios), las funciones encapsulan lógica reutilizable con `def` y `return`, "
            "y los bucles `for` recorren directamente listas, diccionarios o rangos sin manejar índices manuales."
        ),
        "analogia": (
            "Una función es como una receta etiquetada: recibe ingredientes (parámetros), sigue pasos y devuelve un plato listo (`return`) que puedes reutilizar sin volver a escribir todo."
        ),
        "ejemplo": (
            "Función que devuelve el promedio de notas aprobadas (>= 70):\n"
            "def promedio_aprobadas(notas):\n"
            "    aprobadas = [n for n in notas if n >= 70]\n"
            "    return sum(aprobadas) / len(aprobadas) if aprobadas else 0"
        ),
        "ejercicio": {
            "consigna": (
                "Escribe en Python la lógica de una función `contar_pares(numeros)` que reciba una lista de enteros y devuelva cuántos son pares."
            ),
            "pista": (
                "Un número `x` es par cuando el resto de dividirlo por 2 es cero (`x % 2 == 0`). Recorre la lista con `for` e incrementa un contador."
            ),
            "solucion": (
                "def contar_pares(numeros):\n"
                "    total = 0\n"
                "    for x in numeros:\n"
                "        if x % 2 == 0:\n"
                "            total += 1\n"
                "    return total"
            ),
        },
        "errores_comunes": (
            "Error común: usar `print()` en lugar de `return` dentro de una función (hace que devuelva `None`) o modificar una lista mientras la recorres en un `for`."
        ),
    },
    {
        "id": "estructuras_datos",
        "nombre": "Estructuras de Datos",
        "keywords": [
            r"\bestructura[s]? de datos\b", r"\bpila[s]?\b", r"\bstack\b", r"\bcola[s]?\b", r"\bqueue\b",
            r"\barbol(es)?\b", r"\bgrafo[s]?\b", r"\btabla[s]? hash\b", r"\blista[s]? enlazada[s]?\b",
        ],
        "explicacion": (
            "Elegir la estructura de datos correcta define la eficiencia del programa: una Pila (LIFO) saca el último elemento en entrar, "
            "una Cola (FIFO) atiende en orden de llegada, y una Tabla Hash ofrece búsquedas en O(1) promedio mediante clave."
        ),
        "analogia": (
            "Una pila es como apilar platos (tomas primero el de arriba); una cola es como la fila del banco (sale primero quien llegó primero); una tabla hash es como un casillero con número exacto."
        ),
        "ejemplo": (
            "En Python: usa `list` como pila (`append` / `pop`), `collections.deque` como cola (`append` / `popleft` en O(1)), y `dict`/`set` para búsquedas instantáneas por clave."
        ),
        "ejercicio": {
            "consigna": (
                "Quieres implementar el botón 'Deshacer' (Ctrl+Z) de un editor de texto y una fila de impresión de documentos. "
                "¿Qué estructura (pila o cola) usarías para cada caso?"
            ),
            "pista": (
                "En 'Deshacer' necesitas revertir la ÚLTIMA acción; en impresión, el PRIMER documento enviado debe salir primero."
            ),
            "solucion": (
                "Pila (LIFO) para 'Deshacer' (la última acción entra y sale primero) y Cola (FIFO) para la fila de impresión (orden de llegada)."
            ),
        },
        "errores_comunes": (
            "Error común: usar `list.pop(0)` en Python para simular una cola grande (cuesta O(n) porque desplaza todos los elementos); usa `deque.popleft()`."
        ),
    },
    {
        "id": "poo",
        "nombre": "Programación Orientada a Objetos (POO)",
        "keywords": [
            r"\bpoo\b", r"\borientada a objetos\b", r"\bclase[s]?\b", r"\bobjeto[s]?\b",
            r"\bherencia\b", r"\bpolimorfismo\b", r"\bencapsulamiento\b", r"\babstraccion\b",
        ],
        "explicacion": (
            "La POO modela un problema en clases (planos con atributos y métodos) y objetos (instancias concretas). "
            "Sus 4 pilares son encapsulamiento (proteger estado interno), abstracción (exponer solo lo esencial), herencia (reutilizar comportamiento) y polimorfismo (misma interfaz, distintas implementaciones)."
        ),
        "analogia": (
            "Una clase es el plano de una casa; cada casa construida con ese plano es un objeto con su propio color y dirección, pero todas comparten la misma estructura."
        ),
        "ejemplo": (
            "class Vehiculo:\n"
            "    def mover(self): raise NotImplementedError\n"
            "class Bicicleta(Vehiculo):\n"
            "    def mover(self): return 'Pedaleando'\n"
            "Polimorfismo: cualquier subclase responde a `.mover()` a su manera."
        ),
        "ejercicio": {
            "consigna": (
                "Si `CuentaBancaria` oculta `_saldo` y solo permite modificarlo mediante `depositar(monto)` y `retirar(monto)` validando que no quede negativo, "
                "¿qué pilar de POO estás aplicando principalmente?"
            ),
            "pista": (
                "Piensa en el pilar que protege los datos internos de una clase para evitar estados inválidos desde fuera."
            ),
            "solucion": (
                "Encapsulamiento: protege el atributo interno `_saldo` y controla cómo se modifica mediante métodos con reglas de validación."
            ),
        },
        "errores_comunes": (
            "Error común: abusar de la herencia cuando en realidad corresponde composición (si B 'tiene un' A, usa composición; solo usa herencia cuando B 'es un' A)."
        ),
    },
    {
        "id": "algoritmos",
        "nombre": "Algoritmos y Complejidad (Big-O)",
        "keywords": [
            r"\balgoritmo[s]?\b", r"\bbig[\s-]*o\b", r"\bcomplejidad\b", r"\brecursiv",
            r"\bbusqueda binaria\b", r"\bordenamiento\b", r"\bquicksort\b", r"\bmergesort\b", r"\bo\(n",
        ],
        "explicacion": (
            "La notación Big-O mide cómo crece el tiempo o la memoria de un algoritmo al aumentar el tamaño de entrada `n`: "
            "O(1) es constante, O(log n) divide el problema a la mitad cada paso (como búsqueda binaria), O(n) recorre linealmente y O(n²) suele aparecer en bucles anidados."
        ),
        "analogia": (
            "Buscar un nombre en un diccionario página por página es O(n); abrirlo siempre por la mitad y descartar la mitad que no sirve es búsqueda binaria O(log n)."
        ),
        "ejemplo": (
            "Un bucle `for` dentro de otro `for` sobre la misma lista de tamaño `n` ejecuta ~n×n pasos -> complejidad O(n²). "
            "Si reemplazas el bucle interno por una búsqueda en un `set`, baja a O(n)."
        ),
        "ejercicio": {
            "consigna": (
                "Tienes una lista ORDENADA de 1,024 elementos y aplicas búsqueda binaria. "
                "¿Cuál es su complejidad Big-O y aproximadamente cuántas comparaciones máximas necesita?"
            ),
            "pista": (
                "Cada comparación reduce los elementos restantes a la mitad: ¿cuántas veces puedes dividir 1,024 entre 2 hasta llegar a 1?"
            ),
            "solucion": (
                "Su complejidad es O(log n). Como log₂(1024) = 10, necesita como máximo ~10 comparaciones (frente a 1,024 en búsqueda lineal)."
            ),
        },
        "errores_comunes": (
            "Error común: intentar usar búsqueda binaria sobre una lista que NO está ordenada, o escribir recursión sin un caso base claro (desborda la pila)."
        ),
    },
    {
        "id": "redes",
        "nombre": "Redes, IP y Protocolo HTTP",
        "keywords": [
            r"\bred(es)?\b", r"\btcp\b", r"\budp\b", r"\bhttp[s]?\b", r"\bdns\b",
            r"\bsubred", r"\bmodelo osi\b", r"\bdireccion(es)? ip\b", r"\bip\b", r"\bmac\b",
        ],
        "explicacion": (
            "En redes, IP direcciona paquetes entre equipos, DNS traduce nombres de dominio a direcciones IP, "
            "TCP garantiza entrega ordenada y confiable (con acuse de recibo) mientras UDP prioriza baja latencia, y HTTP/HTTPS transporta solicitudes web (GET, POST, códigos 200/401/404/500)."
        ),
        "analogia": (
            "DNS es la agenda de contactos del teléfono; TCP es correo certificado con firma de recibido; UDP es enviar postales rápidas sin esperar confirmación."
        ),
        "ejemplo": (
            "Flujo al abrir `https://ejemplo.edu`: 1) DNS resuelve la IP, 2) TCP + TLS abren canal cifrado (puerto 443), "
            "3) el navegador envía `GET / HTTP/1.1` y el servidor responde `200 OK`."
        ),
        "ejercicio": {
            "consigna": (
                "Para una videollamada en vivo y para descargar un archivo bancario PDF, ¿en cuál usarías UDP y en cuál TCP? ¿Por qué?"
            ),
            "pista": (
                "Piensa en cuál tolera perder un paquete diminuto a cambio de velocidad y en cuál exige que no falte ni un solo byte."
            ),
            "solucion": (
                "UDP para la videollamada (prioriza fluidez y baja latencia) y TCP para el PDF bancario (garantiza integridad y orden exacto de cada paquete)."
            ),
        },
        "errores_comunes": (
            "Error común: confundir HTTP 401 (no autenticado: falta iniciar sesión) con HTTP 403 (autenticado, pero sin permiso para ese recurso)."
        ),
    },
    {
        "id": "seguridad",
        "nombre": "Seguridad Informática",
        "keywords": [
            r"\bseguridad\b", r"\bcifrado\b", r"\bencript", r"\bhash\b", r"\bsql injection\b",
            r"\binyeccion sql\b", r"\bxss\b", r"\bautenticacion\b", r"\bautorizacion\b", r"\bciberseguridad\b",
        ],
        "explicacion": (
            "La seguridad web protege confidencialidad, integridad y disponibilidad. "
            "Las contraseñas se guardan con hash lento + salt (irreversible, como PBKDF2/bcrypt), nunca cifradas en texto reversible; "
            "las consultas SQL siempre deben ir parametrizadas para bloquear SQL Injection."
        ),
        "analogia": (
            "Cifrar es guardar un documento en una caja fuerte con llave (se puede abrir); hacer hash es licuar una fruta (puedes verificar si otra mezcla sabe igual, pero no reconstruir la fruta original)."
        ),
        "ejemplo": (
            "Inseguro: `\"SELECT * FROM users WHERE name = '\" + user + \"'\"` (vulnerable a SQL Injection).\n"
            "Seguro: `cursor.execute(\"SELECT * FROM users WHERE name = %s\", (user,))` (consulta parametrizada)."
        ),
        "ejercicio": {
            "consigna": (
                "¿Por qué se agrega un `salt` único por usuario antes de calcular el hash de su contraseña?"
            ),
            "pista": (
                "Piensa qué ocurriría si dos usuarios eligen la misma contraseña `'123456'` sin salt y un atacante usa tablas precalculadas (rainbow tables)."
            ),
            "solucion": (
                "El salt único hace que dos contraseñas iguales produzcan hashes totalmente distintos e inutiliza ataques con tablas arcoíris precalculadas."
            ),
        },
        "errores_comunes": (
            "Error común: confundir autenticación (quién eres) con autorización (qué tienes permiso de hacer), o usar SHA-256 rápido sin salt para contraseñas."
        ),
    },
    {
        "id": "sistemas_operativos",
        "nombre": "Sistemas Operativos",
        "keywords": [
            r"\bsistema[s]? operativo[s]?\b", r"\bproceso[s]?\b", r"\bhilo[s]?\b", r"\bthread[s]?\b",
            r"\bdeadlock\b", r"\binterbloqueo\b", r"\bmemoria virtual\b", r"\bpaginacion\b", r"\bkernel\b",
        ],
        "explicacion": (
            "El sistema operativo administra CPU, memoria y E/S. Un proceso tiene su propio espacio de memoria aislado, mientras que varios hilos (threads) dentro de un proceso comparten memoria; "
            "un deadlock ocurre cuando dos o más procesos se bloquean mutuamente esperando recursos que tiene el otro."
        ),
        "analogia": (
            "Dos procesos son dos cocinas separadas; dos hilos son dos cocineros compartiendo la misma cocina y utensilios (más rápidos para coordinarse, pero necesitan turnos para no chocar)."
        ),
        "ejemplo": (
            "Ejemplo de deadlock: Proceso A bloquea Recurso 1 y pide Recurso 2, mientras Proceso B bloquea Recurso 2 y pide Recurso 1 -> ninguno avanza jamás."
        ),
        "ejercicio": {
            "consigna": (
                "¿Cuál es la diferencia principal en el uso de memoria entre crear dos procesos independientes vs dos hilos dentro del mismo proceso?"
            ),
            "pista": (
                "Piensa si comparten variables globales y heap o si cada uno tiene su espacio aislado."
            ),
            "solucion": (
                "Cada proceso tiene su propio espacio de memoria aislado (más seguro pero más costoso de crear/comunicar), mientras los hilos comparten el mismo espacio de memoria del proceso."
            ),
        },
        "errores_comunes": (
            "Error común: compartir datos mutables entre hilos sin sincronización (locks/semáforos), provocando condiciones de carrera difíciles de reproducir."
        ),
    },
    {
        "id": "matematicas_ecuaciones",
        "nombre": "Ecuaciones y Álgebra",
        "keywords": [
            r"\becuacion(es)?\b", r"\balgebra\b", r"\bdespej", r"\bfraccion(es)?\b",
            r"\bpolinomio[s]?\b", r"\bcuadratica\b", r"\blineal(es)?\b", r"\bmatematic",
        ],
        "explicacion": (
            "Resolver una ecuación significa aislar la incógnita aplicando la misma operación en ambos lados para mantener la igualdad. "
            "Primero agrupa términos con `x` de un lado y constantes del otro, luego divide por el coeficiente de `x` y verifica sustituyendo."
        ),
        "analogia": (
            "Una ecuación es una balanza en equilibrio: si quitas 5 kilos del plato izquierdo, debes quitar 5 kilos del derecho para que siga nivelada."
        ),
        "ejemplo": (
            "Resolver `3x - 7 = 11`:\n"
            "1) Suma 7 en ambos lados -> `3x = 18`\n"
            "2) Divide para 3 -> `x = 6`\n"
            "3) Verifica: `3(6) - 7 = 18 - 7 = 11` ✓"
        ),
        "ejercicio": {
            "consigna": "Resuelve paso a paso la ecuación lineal: `4x + 5 = 2x + 17`. ¿Cuánto vale `x`?",
            "pista": "Resta `2x` en ambos lados y luego resta `5` en ambos lados.",
            "solucion": "4x - 2x = 17 - 5 -> 2x = 12 -> x = 6. Verificación: 4(6)+5 = 29 y 2(6)+17 = 29.",
        },
        "errores_comunes": (
            "Error común: olvidar cambiar el signo al pasar un término al otro lado, o no distribuir el signo negativo a todo un paréntesis."
        ),
    },
    {
        "id": "matematicas_funciones",
        "nombre": "Funciones y Cálculo",
        "keywords": [
            r"\bcalculo\b", r"\bderivada[s]?\b", r"\bintegral(es)?\b", r"\blimite[s]?\b",
            r"\bdominio\b", r"\brango\b", r"\bfuncion(es)?\b",
        ],
        "explicacion": (
            "Una función asigna a cada entrada `x` del dominio exactamente una salida `f(x)`. "
            "En cálculo, la derivada mide la tasa instantánea de cambio (pendiente de la tangente) y la integral mide la acumulación o área bajo la curva."
        ),
        "analogia": (
            "Si `f(t)` es la distancia recorrida en un viaje, la derivada `f'(t)` es lo que marca el velocímetro en ese instante exacto."
        ),
        "ejemplo": (
            "Regla de la potencia: si `f(x) = 3x² + 4x - 5`, su derivada es `f'(x) = 6x + 4` (bajas el exponente multiplicando y le restas 1; la derivada de una constante es 0)."
        ),
        "ejercicio": {
            "consigna": "Calcula la derivada de `f(x) = 5x³ - 2x + 9` usando la regla de la potencia.",
            "pista": "Aplica `d/dx (a·xⁿ) = a·n·xⁿ⁻¹` término por término y recuerda que la derivada de 9 es 0.",
            "solucion": "`f'(x) = 15x² - 2` (porque 5·3x² = 15x², -2·1x⁰ = -2, y la derivada de 9 es 0).",
        },
        "errores_comunes": (
            "Error común: olvidar evaluar restricciones del dominio (como dividir para cero o raíces cuadradas de negativos en reales)."
        ),
    },
    {
        "id": "probabilidad",
        "nombre": "Probabilidad y Estadística",
        "keywords": [
            r"\bprobabilidad", r"\bestadistica\b", r"\bmedia\b", r"\bmediana\b",
            r"\bdesviacion\b", r"\bvarianza\b", r"\bbayes\b", r"\bcombinatoria\b",
        ],
        "explicacion": (
            "La probabilidad cuantifica qué tan factible es un evento (`casos favorables / casos posibles` si son equiprobables). "
            "En estadística, la media resume el promedio, la mediana es el valor central resistente a extremos y la desviación estándar mide qué tan dispersos están los datos."
        ),
        "analogia": (
            "Si 4 amigos tienen $10 y un millonario entra a la sala, la media se dispara, pero la mediana sigue siendo $10 porque refleja mejor al grupo típico."
        ),
        "ejemplo": (
            "Para los datos `[4, 6, 6, 8, 26]`: media = 10, mediana = 6 (valor central), moda = 6. La mediana evita la distorsión del 26."
        ),
        "ejercicio": {
            "consigna": (
                "Al lanzar un dado justo de 6 caras, ¿cuál es la probabilidad de sacar un número mayor que 4?"
            ),
            "pista": "Cuenta cuántos resultados cumplen ser mayores que 4 (solo 5 y 6) y divide entre los 6 resultados posibles.",
            "solucion": "Hay 2 casos favorables ({5, 6}) de 6 posibles -> P = 2/6 = 1/3 ≈ 33.3%.",
        },
        "errores_comunes": (
            "Error común: multiplicar probabilidades de eventos que NO son independientes sin considerar la probabilidad condicional."
        ),
    },
    {
        "id": "lectura",
        "nombre": "Comprensión Lectora",
        "keywords": [r"\blectura\b", r"\bcomprension\b", r"\bidea principal\b", r"\binferencia\b", r"\btexto\b"],
        "explicacion": (
            "Para comprender bien un texto, identifica primero el tema general, luego la idea principal de cada párrafo y distingue hechos de opiniones o ejemplos secundarios."
        ),
        "analogia": (
            "Es como ver el mapa de un edificio: primero ubicas los pisos principales (ideas centrales) y después los detalles de cada habitación (ejemplos)."
        ),
        "ejemplo": (
            "Técnica en 3 pasos: 1) Lee la pregunta primero, 2) Subraya verbos y conectores ('sin embargo', 'por lo tanto'), 3) Resume cada párrafo en una frase propia."
        ),
        "ejercicio": {
            "consigna": (
                "En la frase: 'Aunque la energía solar requiere inversión inicial, reduce costos a largo plazo y evita emisiones', ¿cuál es la idea principal que defiende el autor?"
            ),
            "pista": "Observa qué parte viene después del conector concesivo 'Aunque...': ahí suele estar la tesis principal.",
            "solucion": "La idea principal es que la energía solar es beneficiosa a largo plazo por ahorro económico y menor contaminación, pese a su costo inicial.",
        },
        "errores_comunes": (
            "Error común: elegir una opción verdadera pero secundaria (un detalle o ejemplo) en vez de la idea central del párrafo."
        ),
    },
    {
        "id": "ortografia",
        "nombre": "Ortografía y Acentuación",
        "keywords": [r"\bortografia\b", r"\bacento\b", r"\btilde[s]?\b", r"\baguda[s]?\b", r"\besdrujula[s]?\b"],
        "explicacion": (
            "Las reglas de acentuación dependen de la sílaba tónica: agudas llevan tilde si terminan en n, s o vocal; graves si NO terminan en n, s o vocal; esdrújulas siempre llevan tilde."
        ),
        "analogia": (
            "Es una regla espejo entre agudas y graves: lo que hace llevar tilde a una aguda (terminar en n, s o vocal) es justo lo que se la quita a una grave."
        ),
        "ejemplo": (
            "`canción` (aguda en n -> tilde), `árbol` (grave en l -> tilde), `rápido` (esdrújula -> siempre tilde), `examen` (grave en n -> sin tilde)."
        ),
        "ejercicio": {
            "consigna": "¿Cuál de estas palabras lleva tilde y por qué: `volumen`, `dificil`, `reloj`?",
            "pista": "Ubica la sílaba fuerte de cada palabra y mira en qué letra termina.",
            "solucion": "`difícil` lleva tilde porque es grave (sílaba fuerte `fi`) y termina en `l` (no es n, s ni vocal). `volumen` es grave terminada en `n` y `reloj` es aguda terminada en `j`."
        },
        "errores_comunes": (
            "Error común: tildar graves terminadas en n o s (`exámen` es incorrecto; es `examen`, mientras `exámenes` sí lleva tilde por ser esdrújula)."
        ),
    },
    {
        "id": "biologia",
        "nombre": "Biología y la Célula",
        "keywords": [r"\bcelula[s]?\b", r"\bbiologia\b", r"\bciencias naturales\b", r"\bmitocondria\b", r"\badn\b", r"\beucariota\b"],
        "explicacion": (
            "La célula es la unidad estructural y funcional de los seres vivos. Las células eucariotas tienen núcleo definido y organelos especializados (como mitocondrias para energía y ribosomas para proteínas), mientras las procariotas no tienen núcleo rodeado por membrana."
        ),
        "analogia": (
            "La célula es como una ciudad: el núcleo es la alcaldía con los planos (ADN), la mitocondria es la central eléctrica y la membrana es la frontera que controla qué entra y sale."
        ),
        "ejemplo": (
            "Diferencia rápida: Célula vegetal tiene pared celular y cloroplastos (fotosíntesis); la célula animal no los tiene, pero ambas poseen núcleo y mitocondrias."
        ),
        "ejercicio": {
            "consigna": "¿Qué organelo celular produce la mayor parte de la energía (ATP) mediante la respiración celular?",
            "pista": "Recuerda la analogía de la 'central eléctrica' de la célula.",
            "solucion": "La mitocondria, encargada de la respiración celular para producir ATP.",
        },
        "errores_comunes": (
            "Error común: pensar que solo las células animales tienen mitocondrias; las células vegetales también tienen mitocondrias además de cloroplastos."
        ),
    },
    {
        "id": "historia",
        "nombre": "Historia y Estudios Sociales",
        "keywords": [r"\bhistoria\b", r"\bgeografia\b", r"\bestudios sociales\b", r"\brevolucion\b", r"\bindependencia\b"],
        "explicacion": (
            "Estudiar historia no es memorizar fechas aisladas, sino conectar causas, actores y consecuencias en una línea de tiempo clara."
        ),
        "analogia": (
            "Cada proceso histórico funciona como fichas de dominó: una crisis económica o política (causa) empuja cambios sociales (evento) que transforman instituciones (consecuencias)."
        ),
        "ejemplo": (
            "Para cualquier tema histórico usa la ficha C-E-C: Causas (qué lo detonó), Evento central (quiénes y cuándo), Consecuencias (qué cambió después)."
        ),
        "ejercicio": {
            "consigna": "Elige un proceso histórico que estés viendo y nombra 1 causa económica/política y 1 consecuencia duradera.",
            "pista": "Pregúntate qué problema existía ANTES del hecho y qué institución o derecho cambió DESPUÉS.",
            "solucion": "Por ejemplo, en la Revolución Industrial: causa = mecanización y acumulación de capital; consecuencia = urbanización acelerada y surgimiento de derechos laborales.",
        },
        "errores_comunes": (
            "Error común: describir solo la fecha sin explicar por qué ocurrió ni qué consecuencias dejó."
        ),
    },
]

_TEMAS_POR_ID: Dict[str, Dict[str, Any]] = {t["id"]: t for t in TEMAS_PEDAGOGICOS}

BANCO_PREGUNTAS_DOCENTE: Dict[str, List[Dict[str, Any]]] = {
    "sql_join": [
        {
            "enunciado": "¿Qué diferencia principal existe entre INNER JOIN y LEFT JOIN?",
            "opciones": [
                "INNER JOIN solo devuelve coincidencias en ambas tablas; LEFT JOIN conserva todas las filas de la tabla izquierda.",
                "LEFT JOIN ordena automáticamente los resultados de menor a mayor.",
                "INNER JOIN permite unir tablas sin necesidad de condición ON.",
                "LEFT JOIN elimina las filas donde existan valores NULL.",
            ],
            "correcta": "A",
        },
        {
            "enunciado": "¿Qué ocurre si escribes un JOIN entre dos tablas de 100 filas y omites la cláusula ON?",
            "opciones": [
                "La consulta devuelve 0 filas por seguridad.",
                "Se genera un producto cartesiano (10,000 filas combinadas).",
                "SQL usa automáticamente la primera columna de cada tabla.",
                "Solo devuelve los primeros 100 registros.",
            ],
            "correcta": "B",
        },
        {
            "enunciado": "En un LEFT JOIN entre `clientes c` y `pedidos p`, ¿qué valor toman las columnas de `p` para un cliente sin pedidos?",
            "opciones": ["0", "Cadena vacía ''", "NULL", "Se omite ese cliente del resultado"],
            "correcta": "C",
        },
    ],
    "normalizacion": [
        {
            "enunciado": "Una tabla guarda varios teléfonos separados por coma en una sola celda (`'09911, 09822'`). ¿Qué forma normal viola?",
            "opciones": ["Primera Forma Normal (1FN)", "Segunda Forma Normal (2FN)", "Tercera Forma Normal (3FN)", "Ninguna"],
            "correcta": "A",
        },
        {
            "enunciado": "¿Qué problema elimina específicamente la Tercera Forma Normal (3FN)?",
            "opciones": [
                "Tablas sin llave primaria.",
                "Dependencias transitivas entre columnas no clave.",
                "Consultas lentas por falta de índices.",
                "Duplicidad de nombres de bases de datos.",
            ],
            "correcta": "B",
        },
        {
            "enunciado": "¿Cuándo aplica la verificación de Segunda Forma Normal (2FN)?",
            "opciones": [
                "Solo en bases de datos NoSQL.",
                "Únicamente cuando una tabla tiene más de 10 columnas.",
                "Cuando la tabla tiene una llave primaria compuesta y existen dependencias parciales.",
                "Cada vez que se usa una llave foránea.",
            ],
            "correcta": "C",
        },
    ],
    "sql_consultas": [
        {
            "enunciado": "¿Qué cláusula SQL debes usar para filtrar grupos cuyo `AVG(puntaje)` sea menor a 70?",
            "opciones": ["WHERE", "HAVING", "ORDER BY", "DISTINCT"],
            "correcta": "B",
        },
        {
            "enunciado": "¿Cuál es el orden lógico de evaluación correcto en SQL?",
            "opciones": [
                "SELECT -> FROM -> WHERE -> GROUP BY",
                "FROM -> GROUP BY -> WHERE -> HAVING -> SELECT",
                "FROM -> WHERE -> GROUP BY -> HAVING -> SELECT -> ORDER BY",
                "WHERE -> FROM -> SELECT -> ORDER BY",
            ],
            "correcta": "C",
        },
        {
            "enunciado": "¿Para qué sirve `GROUP BY` en una consulta con `COUNT(*)`?",
            "opciones": [
                "Para eliminar tablas duplicadas.",
                "Para agrupar filas con el mismo valor en una columna y calcular agregaciones por grupo.",
                "Para ordenar alfabéticamente las columnas.",
                "Para unir dos bases de datos distintas.",
            ],
            "correcta": "B",
        },
    ],
    "python": [
        {
            "enunciado": "Si una función en Python usa `print(resultado)` en lugar de `return resultado`, ¿qué devuelve al llamarla?",
            "opciones": ["El valor impreso", "0", "None", "Un error de sintaxis"],
            "correcta": "C",
        },
        {
            "enunciado": "¿Cómo se delimitan los bloques de código dentro de un `if` o `for` en Python?",
            "opciones": ["Con llaves `{ }`", "Con punto y coma `;`", "Mediante indentación consistente", "Con palabras `BEGIN` y `END`"],
            "correcta": "C",
        },
        {
            "enunciado": "¿Qué devuelve la expresión `[n for n in [1, 2, 3, 4] if n % 2 == 0]`?",
            "opciones": ["[1, 3]", "[2, 4]", "[0, 2, 4]", "6"],
            "correcta": "B",
        },
    ],
    "estructuras_datos": [
        {
            "enunciado": "¿Qué estructura de datos es más adecuada para implementar el historial de 'Deshacer' (Ctrl+Z)?",
            "opciones": ["Cola (FIFO)", "Pila (LIFO)", "Grafo dirigido", "Árbol binario"],
            "correcta": "B",
        },
        {
            "enunciado": "¿Cuál es la complejidad promedio de búsqueda por clave en una tabla hash (`dict` o `set`)?",
            "opciones": ["O(1)", "O(log n)", "O(n)", "O(n²)"],
            "correcta": "A",
        },
        {
            "enunciado": "En Python, ¿por qué conviene usar `collections.deque.popleft()` en lugar de `list.pop(0)` para una cola grande?",
            "opciones": [
                "Porque `list` no permite guardar números.",
                "Porque `popleft()` cuesta O(1) y `list.pop(0)` desplaza todos los elementos en O(n).",
                "Porque `deque` ordena los elementos automáticamente.",
                "No existe diferencia de rendimiento.",
            ],
            "correcta": "B",
        },
    ],
    "poo": [
        {
            "enunciado": "Ocultar `_saldo` y permitir modificarlo solo con métodos que validen reglas de negocio es un ejemplo de:",
            "opciones": ["Polimorfismo", "Encapsulamiento", "Herencia múltiple", "Recursividad"],
            "correcta": "B",
        },
        {
            "enunciado": "¿Qué permite el polimorfismo en POO?",
            "opciones": [
                "Que distintas subclases respondan a la misma interfaz/método con su propia implementación.",
                "Eliminar la necesidad de crear clases.",
                "Copiar atributos privados sin validación.",
                "Ejecutar programas sin memoria RAM.",
            ],
            "correcta": "A",
        },
        {
            "enunciado": "¿Cuándo es preferible usar composición en lugar de herencia?",
            "opciones": [
                "Cuando la relación entre clases es 'tiene un' en vez de 'es un'.",
                "Nunca; siempre se debe heredar.",
                "Solo en lenguajes funcionales.",
                "Cuando una clase no tiene métodos.",
            ],
            "correcta": "A",
        },
    ],
    "algoritmos": [
        {
            "enunciado": "¿Qué requisito previo es indispensable para aplicar búsqueda binaria sobre una lista?",
            "opciones": ["Que tenga longitud par.", "Que esté ordenada.", "Que no contenga enteros.", "Que esté guardada en una pila."],
            "correcta": "B",
        },
        {
            "enunciado": "¿Cuál es la complejidad temporal de dos bucles `for` anidados que recorren por completo una lista de tamaño `n`?",
            "opciones": ["O(1)", "O(log n)", "O(n)", "O(n²)"],
            "correcta": "D",
        },
        {
            "enunciado": "¿Qué ocurre en una función recursiva si falta un caso base alcanzable?",
            "opciones": [
                "Devuelve 0 automáticamente.",
                "Se detiene en la décima llamada.",
                "Produce recursión infinita y desbordamiento de pila (stack overflow).",
                "Se transforma en un bucle O(1).",
            ],
            "correcta": "C",
        },
    ],
    "redes": [
        {
            "enunciado": "¿Qué protocolo de transporte elegirías para una videollamada en tiempo real que prioriza baja latencia?",
            "opciones": ["TCP", "UDP", "SMTP", "FTP"],
            "correcta": "B",
        },
        {
            "enunciado": "¿Qué diferencia hay entre los códigos HTTP 401 y 403?",
            "opciones": [
                "401 indica falta de autenticación; 403 indica usuario autenticado sin permiso para el recurso.",
                "401 es error del servidor y 403 es éxito.",
                "Ambos significan recurso no encontrado.",
                "403 solo aplica a imágenes.",
            ],
            "correcta": "A",
        },
        {
            "enunciado": "¿Cuál es la función principal del sistema DNS?",
            "opciones": [
                "Cifrar contraseñas en el navegador.",
                "Traducir nombres de dominio legibles a direcciones IP.",
                "Comprimir paquetes de video.",
                "Asignar puertos USB.",
            ],
            "correcta": "B",
        },
    ],
    "seguridad": [
        {
            "enunciado": "¿Cómo deben almacenarse las contraseñas de usuarios en una base de datos?",
            "opciones": [
                "En texto plano con respaldo diario.",
                "Cifradas con una clave fija fácil de revertir.",
                "Con un algoritmo de hash lento y un salt único por usuario (ej. PBKDF2/bcrypt).",
                "Codificadas únicamente en Base64.",
            ],
            "correcta": "C",
        },
        {
            "enunciado": "¿Cuál es la medida principal para prevenir SQL Injection?",
            "opciones": [
                "Usar consultas parametrizadas (prepared statements).",
                "Ocultar el nombre de las tablas en el HTML.",
                "Cambiar GET por POST.",
                "Usar contraseñas de 8 caracteres.",
            ],
            "correcta": "A",
        },
        {
            "enunciado": "¿Qué diferencia existe entre autenticación y autorización?",
            "opciones": [
                "Son sinónimos exactos.",
                "Autenticación verifica quién eres; autorización verifica qué permisos tienes.",
                "Autorización ocurre antes de iniciar sesión.",
                "Autenticación solo aplica a administradores.",
            ],
            "correcta": "B",
        },
    ],
    "sistemas_operativos": [
        {
            "enunciado": "¿Cuál es la diferencia clave de memoria entre dos procesos independientes y dos hilos del mismo proceso?",
            "opciones": [
                "Los procesos comparten memoria y los hilos la aíslan.",
                "Cada proceso tiene espacio de memoria aislado; los hilos del mismo proceso comparten memoria.",
                "Los hilos no pueden ejecutarse en CPU.",
                "No existe diferencia de memoria.",
            ],
            "correcta": "B",
        },
        {
            "enunciado": "¿Qué describe mejor un deadlock (interbloqueo)?",
            "opciones": [
                "Un disco lleno al 100%.",
                "Dos o más procesos bloqueados indefinidamente esperando recursos que retiene el otro.",
                "El apagado programado del kernel.",
                "Un error de compilación en Python.",
            ],
            "correcta": "B",
        },
        {
            "enunciado": "¿Por qué se utilizan locks o semáforos al compartir datos entre hilos?",
            "opciones": [
                "Para evitar condiciones de carrera sobre estado mutable compartido.",
                "Para aumentar la resolución de pantalla.",
                "Para eliminar la memoria virtual.",
                "Para convertir hilos en archivos.",
            ],
            "correcta": "A",
        },
    ],
    "matematicas_ecuaciones": [
        {
            "enunciado": "En la ecuación lineal `3x - 7 = 11`, ¿cuál es el valor correcto de `x`?",
            "opciones": ["x = 4", "x = 6", "x = 8", "x = 18"],
            "correcta": "B",
        },
        {
            "enunciado": "Al resolver `4x + 5 = 2x + 17`, ¿qué paso inicial mantiene correctamente el equilibrio de la igualdad?",
            "opciones": [
                "Restar `2x` en ambos lados de la ecuación.",
                "Sumar `5` solo en el lado derecho.",
                "Dividir `17` entre `4` antes de agrupar.",
                "Cambiar el signo únicamente al término `4x`.",
            ],
            "correcta": "A",
        },
        {
            "enunciado": "¿Cuál es la mejor forma de verificar la solución hallada para una ecuación?",
            "opciones": [
                "Comprobar que el resultado sea positivo.",
                "Sustituir el valor encontrado en la ecuación original y verificar que ambos lados sean iguales.",
                "Volver a leer solo el último paso.",
                "Redondear al entero más cercano.",
            ],
            "correcta": "B",
        },
    ],
    "matematicas_funciones": [
        {
            "enunciado": "¿Cuál es la derivada de `f(x) = 3x² + 4x - 5`?",
            "opciones": ["6x + 4", "3x + 4", "6x - 5", "x³ + 2x²"],
            "correcta": "A",
        },
        {
            "enunciado": "Si `f(t)` representa la distancia recorrida en el tiempo `t`, ¿qué representa `f'(t)`?",
            "opciones": ["El área total", "La velocidad instantánea", "El tiempo inicial", "La distancia promedio"],
            "correcta": "B",
        },
        {
            "enunciado": "¿Qué condición debe cumplir una relación para ser una función de `x`?",
            "opciones": [
                "Cada valor de `x` en el dominio tiene exactamente una imagen `f(x)`.",
                "Debe ser siempre creciente.",
                "No puede tomar valores negativos.",
                "Debe pasar por el origen (0,0).",
            ],
            "correcta": "A",
        },
    ],
    "probabilidad": [
        {
            "enunciado": "Al lanzar un dado justo de 6 caras, ¿cuál es la probabilidad de obtener un número mayor que 4?",
            "opciones": ["1/6", "1/3", "1/2", "2/3"],
            "correcta": "B",
        },
        {
            "enunciado": "¿Qué medida de tendencia central es más resistente a un valor extremo atípico?",
            "opciones": ["Media aritmética", "Mediana", "Rango", "Varianza"],
            "correcta": "B",
        },
        {
            "enunciado": "Para el conjunto `[4, 6, 6, 8, 26]`, ¿cuál es la mediana?",
            "opciones": ["6", "8", "10", "26"],
            "correcta": "A",
        },
    ],
    "lectura": [
        {
            "enunciado": "¿Qué distingue a la idea principal de un párrafo frente a las ideas secundarias?",
            "opciones": [
                "Siempre es la última frase del texto.",
                "Resume el mensaje central sin el cual el párrafo pierde sentido global.",
                "Contiene exclusivamente fechas y cifras.",
                "Es siempre el ejemplo más largo.",
            ],
            "correcta": "B",
        },
        {
            "enunciado": "En una oración con el conector 'Aunque...', ¿dónde suele ubicarse la tesis que defiende el autor?",
            "opciones": [
                "En la cláusula principal que sigue a la concesión.",
                "Solo en el título del documento.",
                "En las notas al pie.",
                "Nunca hay tesis si aparece 'aunque'.",
            ],
            "correcta": "A",
        },
        {
            "enunciado": "¿Qué acción ayuda más a comprobar si comprendiste un texto?",
            "opciones": [
                "Subrayar todas las palabras.",
                "Resumir cada párrafo con tus propias palabras identificando tesis y argumentos.",
                "Memorizar la primera línea.",
                "Saltar los conectores lógicos.",
            ],
            "correcta": "B",
        },
    ],
    "ortografia": [
        {
            "enunciado": "¿Cuándo llevan tilde las palabras agudas?",
            "opciones": [
                "Siempre, sin excepción.",
                "Cuando terminan en n, s o vocal.",
                "Cuando NO terminan en n, s ni vocal.",
                "Solo cuando tienen más de cuatro sílabas.",
            ],
            "correcta": "B",
        },
        {
            "enunciado": "¿Cuál de las siguientes palabras está correctamente acentuada?",
            "opciones": ["exámen", "difícil", "volúmen", "relój"],
            "correcta": "B",
        },
        {
            "enunciado": "¿Por qué lleva tilde la palabra `exámenes`?",
            "opciones": ["Es aguda terminada en s.", "Es grave terminada en s.", "Es esdrújula (siempre lleva tilde).", "Es monosílaba."],
            "correcta": "C",
        },
    ],
    "biologia": [
        {
            "enunciado": "¿Qué organelo celular produce la mayor parte del ATP mediante respiración celular?",
            "opciones": ["Mitocondria", "Ribosoma", "Pared celular", "Vacuola"],
            "correcta": "A",
        },
        {
            "enunciado": "¿Qué característica diferencia a una célula eucariota de una procariota?",
            "opciones": [
                "La eucariota posee núcleo definido rodeado por membrana.",
                "La procariota tiene más núcleos.",
                "La eucariota carece de ADN.",
                "Solo la procariota es un ser vivo.",
            ],
            "correcta": "A",
        },
        {
            "enunciado": "¿Qué estructuras están presentes en la célula vegetal pero no en la célula animal típica?",
            "opciones": ["Núcleo y mitocondrias", "Pared celular y cloroplastos", "Membrana plasmática y ribosomas", "ADN y citoplasma"],
            "correcta": "B",
        },
    ],
    "historia": [
        {
            "enunciado": "¿Qué elementos conviene conectar para analizar rigurosamente un proceso histórico?",
            "opciones": [
                "Solo memorizar el año exacto.",
                "Causas, actores/evento central y consecuencias duraderas.",
                "Únicamente el mapa actual.",
                "Nombres propios sin contexto.",
            ],
            "correcta": "B",
        },
        {
            "enunciado": "En la Revolución Industrial, ¿cuál fue una consecuencia social duradera?",
            "opciones": [
                "Desaparición de las ciudades.",
                "Urbanización acelerada y surgimiento de movimientos por derechos laborales.",
                "Fin del comercio internacional.",
                "Eliminación de toda maquinaria.",
            ],
            "correcta": "B",
        },
        {
            "enunciado": "¿Por qué estudiar solo fechas aisladas limita la comprensión histórica?",
            "opciones": [
                "Porque impide comprender las relaciones causa-efecto que explican los cambios sociales.",
                "Porque las fechas no existen en los documentos.",
                "Porque la historia no tiene cronología.",
                "Porque los eventos nunca tienen causas.",
            ],
            "correcta": "A",
        },
    ],
}


class AIFeedbackEngine:
    def __init__(self, db: Optional[Session] = None) -> None:
        self.ai_enabled = self._config_value(db, "ai_enabled", "AI_ENABLED", "false").lower() == "true"
        self.provider = self._config_value(db, "ai_provider", "AI_PROVIDER", "openai").lower()
        self.model = self._config_value(db, "ai_model", "AI_MODEL", "") or (
            "llama3.2" if self.provider == "local_ollama" else "gpt-4o-mini"
        )
        # Proveedor generico (Groq, Together, OpenRouter, vLLM local, etc.): misma API que OpenAI, otra base_url.
        self.base_url = self._config_value(db, "ai_base_url", "AI_BASE_URL", "") or None
        ollama_default = (os.getenv("OLLAMA_BASE_URL") or "http://127.0.0.1:11434").rstrip("/")
        self.ollama_base_url = (
            (self.base_url or ollama_default).rstrip("/")
            if self.provider == "local_ollama"
            else ollama_default
        )
        self.openai_api_key = self._config_value(db, "openai_api_key", "OPENAI_API_KEY", "")
        self.anthropic_api_key = self._config_value(db, "anthropic_api_key", "ANTHROPIC_API_KEY", "")
        self.gemini_api_key = self._config_value(db, "gemini_api_key", "GEMINI_API_KEY", "") or os.getenv(
            "GOOGLE_API_KEY", ""
        )
        # Key propia de "openai_compatible". NO cae a openai_api_key: ese fallback reenviaria
        # silenciosamente la key de OpenAI a un base_url de terceros (Groq, OpenRouter, etc.).
        self.ai_api_key = self._config_value(db, "ai_api_key", "AI_API_KEY", "")
        self.system_prompt_custom = self._config_value(db, "ai_system_prompt", "AI_SYSTEM_PROMPT", "").strip()
        self.system_prompt = self.system_prompt_custom or DEFAULT_SYSTEM_PROMPT

    def is_provider_ready(self) -> bool:
        if self.provider == "openai":
            return bool(self.openai_api_key)
        if self.provider == "openai_compatible":
            return bool(self.ai_api_key)
        if self.provider == "anthropic":
            return bool(self.anthropic_api_key)
        if self.provider == "gemini":
            return bool(self.gemini_api_key)
        if self.provider == "local_ollama":
            return bool(self.ollama_base_url)
        return False

    def get_status(self) -> Dict[str, Any]:
        provider_ready = self.is_provider_ready()
        return {
            "ai_enabled": self.ai_enabled,
            "provider": self.provider,
            "model": self.model,
            "provider_ready": provider_ready,
            "modo_actual": "ia" if (self.ai_enabled and provider_ready) else "reglas",
            "ai_system_prompt": self.system_prompt_custom or None,
            "ai_system_prompt_default": DEFAULT_SYSTEM_PROMPT,
            "ai_system_prompt_efectivo": self.system_prompt,
            "ai_system_prompt_custom_activo": bool(self.system_prompt_custom),
        }

    def _system_prompt_con_formato(self, modo: str = "chat") -> str:
        """Combina el system prompt efectivo (custom o default) con el guardrail interno JSON."""
        base = (self.system_prompt or DEFAULT_SYSTEM_PROMPT).strip()
        if modo == "feedback":
            return base + _JSON_GUARDRAIL_FEEDBACK
        return base + _JSON_GUARDRAIL_CHAT

    def _config_value(self, db: Optional[Session], clave: str, env_var: str, default: str = "") -> str:
        """Lee primero AppConfig (BD); si no hay fila, cae a la env var (comportamiento actual)."""
        if db is not None:
            from models import AppConfig

            row = db.query(AppConfig).filter(AppConfig.clave == clave).first()
            if row is not None and row.valor is not None:
                return row.valor
        return os.getenv(env_var, default)

    def _log_failure(self, stage: str, exc: Optional[Exception] = None) -> None:
        # Do not log exception messages: URLs may contain keys or student data.
        status = getattr(exc, "status_code", None) or getattr(exc, "code", None)
        logger.warning(
            "AI provider failure provider=%s stage=%s error=%s status=%s",
            self.provider, stage, type(exc).__name__ if exc else "InvalidResponse",
            status if isinstance(status, int) else "unknown",
        )

    def _formatear_diagnostico_para_prompt(
        self,
        perfil: Optional[Dict] = None,
        diagnostico: Optional[Dict] = None,
    ) -> str:
        """Resume el diagnóstico estructurado en texto compacto para enriquecer prompts de LLM."""
        diag = diagnostico or (perfil.get("diagnostico") if isinstance(perfil, dict) else None) or {}
        lineas: List[str] = []

        if isinstance(perfil, dict):
            if perfil.get("total_intentos") is not None:
                lineas.append(f"- Total de intentos registrados: {perfil['total_intentos']}")
            if perfil.get("racha_dias") is not None:
                lineas.append(f"- Racha actual: {perfil['racha_dias']} día(s)")

        err_det = diag.get("errores_detallados") or {}
        if err_det.get("cronicos"):
            lineas.append("- Errores crónicos recurrentes: " + ", ".join(err_det["cronicos"][:3]))
        if err_det.get("superados"):
            lineas.append("- Errores superados recientemente: " + ", ".join(err_det["superados"][:3]))

        vel = diag.get("perfil_velocidad") or {}
        if vel.get("perfil") and vel.get("perfil") != "sin_datos":
            lineas.append(
                f"- Perfil velocidad x precisión: {vel['perfil']} ({vel.get('etiqueta', '')}, "
                f"tiempo promedio {vel.get('tiempo_promedio_s')}s)"
            )

        tend_det = diag.get("tendencia_detalle") or {}
        if tend_det.get("consistencia") and tend_det.get("consistencia") != "sin_datos":
            lineas.append(
                f"- Pendiente tendencia: {tend_det.get('pendiente', 0)} pts/intento, "
                f"consistencia {tend_det.get('consistencia')}"
            )

        dominio = diag.get("dominio_temas") or []
        if dominio:
            debiles = [f"{t['tema']} ({t['promedio']}/100, {t['estado']})" for t in dominio[:3]]
            lineas.append("- Temas prioritarios (más débiles primero): " + "; ".join(debiles))

        plan = diag.get("plan_estudio") or []
        if plan:
            pasos = [f"[{p['prioridad']}] {p['titulo']}" for p in plan[:3]]
            lineas.append("- Plan de estudio recomendado: " + " | ".join(pasos))

        return "\n".join(lineas)

    def _build_prompt(
        self,
        puntaje: float,
        tendencia: str,
        nivel: str,
        errores_frecuentes: Optional[List[str]],
        tema: Optional[str],
        mensaje_base: str,
        recomendacion_base: str,
        materia: Optional[str] = None,
        tiempo_respuesta: Optional[float] = None,
        promedio_historico: Optional[float] = None,
        diagnostico: Optional[Dict] = None,
    ) -> str:
        errores_txt = ", ".join(errores_frecuentes) if errores_frecuentes else "sin errores frecuentes detectados"
        tema_txt = tema or materia or "tema general"
        extras: List[str] = []
        if materia and materia != tema:
            extras.append(f"- Materia: {materia}")
        if tiempo_respuesta is not None:
            extras.append(f"- Tiempo de respuesta del intento: {tiempo_respuesta:g} segundos")
        if promedio_historico is not None:
            extras.append(f"- Promedio histórico previo: {promedio_historico:g}/100")

        diag_txt = self._formatear_diagnostico_para_prompt(diagnostico=diagnostico)
        extras_bloque = ("\n" + "\n".join(extras)) if extras else ""
        diag_bloque = f"\n\nDiagnóstico pedagógico estructurado:\n{diag_txt}" if diag_txt else ""

        return (
            "Eres un tutor académico experto en una plataforma educativa gamificada. "
            "Genera feedback breve, específico, motivador y accionable en español. "
            "Evita elogios genéricos vacíos: nombra el tema exacto, conecta con los datos del diagnóstico "
            "(velocidad, errores crónicos o superados, comparación con promedio) y da un paso concreto. "
            "No inventes datos.\n\n"
            f"Datos del intento:\n"
            f"- Puntaje: {puntaje}/100\n"
            f"- Tendencia: {tendencia}\n"
            f"- Nivel recomendado: {nivel}\n"
            f"- Tema: {tema_txt}\n"
            f"- Errores frecuentes: {errores_txt}"
            f"{extras_bloque}\n"
            f"- Mensaje base por reglas: {mensaje_base}\n"
            f"- Recomendación base por reglas: {recomendacion_base}"
            f"{diag_bloque}\n\n"
            "Responde SOLO en formato JSON válido con estas llaves exactas:\n"
            '{"mensaje":"...","recomendacion":"..."}'
        )

    def _build_chat_prompt(
        self,
        mensaje_usuario: str,
        historial: Optional[List[Dict[str, str]]],
        contexto_estudiante: Optional[str],
        perfil_estudiante: Optional[Dict] = None,
    ) -> str:
        historial_txt = ""
        if historial:
            lineas = []
            for item in historial[-6:]:
                rol = item.get("rol", "user")
                mensaje = item.get("mensaje", "")
                lineas.append(f"- {rol}: {mensaje}")
            historial_txt = "\n".join(lineas)

        contexto_txt = contexto_estudiante or "sin contexto adicional"
        diag_txt = self._formatear_diagnostico_para_prompt(perfil=perfil_estudiante)
        diag_bloque = f"\n\nDiagnóstico estructurado del estudiante:\n{diag_txt}" if diag_txt else ""

        perfil_dict = perfil_estudiante if isinstance(perfil_estudiante, dict) else {}
        seccion = normalizar_seccion(perfil_dict.get("seccion_actual"), rol="estudiante")
        info_sec = GUIA_PLATAFORMA.get(seccion) or GUIA_PLATAFORMA["chat"]
        cursos_inscritos = perfil_dict.get("cursos_inscritos") or []
        cursos_txt = (
            f"\n- Cursos en los que está matriculado ({len(cursos_inscritos)}): "
            + ", ".join(str(c) for c in cursos_inscritos[:6])
            if cursos_inscritos
            else ""
        )

        return (
            "Responde al estudiante usando su contexto académico real y siguiendo las instrucciones del sistema. "
            "Adapta tu guía a la pantalla actual si pregunta cómo usar la plataforma; para dudas académicas "
            "prioriza sus errores crónicos o temas débiles cuando sea pertinente y usa el historial para mantener "
            "continuidad multi-turno. No inventes datos ni funciones inexistentes.\n\n"
            f"Pantalla actual: {info_sec['titulo']} (`{seccion}`) — {info_sec['resumen']}\n"
            f"Mapa real de pestañas del estudiante:\n{_mapa_plataforma_compacto('estudiante')}\n\n"
            f"Contexto del estudiante: {contexto_txt}{cursos_txt}"
            f"{diag_bloque}\n\n"
            f"Historial reciente:\n{historial_txt or 'sin historial'}\n\n"
            f"Mensaje actual del estudiante: {mensaje_usuario}\n\n"
            "Responde SOLO en formato JSON válido con esta llave exacta:\n"
            '{"respuesta":"..."}'
        )

    def _extraer_perfil_contexto(
        self,
        contexto_estudiante: Optional[str],
        perfil_estudiante: Optional[Dict] = None,
    ) -> Dict:
        """Combina perfil estructurado (incluyendo diagnóstico) con datos extraídos de contexto_estudiante."""
        datos: Dict[str, Any] = {
            "nombre": None,
            "nivel_actual": None,
            "promedio": None,
            "tendencia": None,
            "errores_frecuentes": [],
            "total_intentos": None,
            "racha_dias": None,
            "puntos_totales": None,
            "seccion_actual": None,
            "cursos_inscritos": [],
            "diagnostico": {},
        }
        if contexto_estudiante:
            for parte in contexto_estudiante.split("|"):
                segmento = parte.strip()
                lower = segmento.lower()
                if lower.startswith("nombre:"):
                    datos["nombre"] = segmento.split(":", 1)[1].strip() or None
                elif lower.startswith("nivel:"):
                    datos["nivel_actual"] = segmento.split(":", 1)[1].strip().lower() or None
                elif lower.startswith("promedio:"):
                    try:
                        datos["promedio"] = float(segmento.split(":", 1)[1].strip())
                    except ValueError:
                        pass
                elif lower.startswith("tendencia:"):
                    datos["tendencia"] = segmento.split(":", 1)[1].strip().lower() or None
                elif lower.startswith("racha:"):
                    try:
                        datos["racha_dias"] = int(segmento.split(":", 1)[1].strip())
                    except ValueError:
                        pass
                elif lower.startswith("errores frecuentes:"):
                    crudo = segmento.split(":", 1)[1].strip()
                    if crudo:
                        datos["errores_frecuentes"] = [e.strip() for e in crudo.split(",") if e.strip()]
                elif lower.startswith("sección:") or lower.startswith("seccion:"):
                    datos["seccion_actual"] = segmento.split(":", 1)[1].strip() or None

        if isinstance(perfil_estudiante, dict):
            for clave in (
                "nombre", "nivel_actual", "promedio", "tendencia",
                "total_intentos", "racha_dias", "puntos_totales", "seccion_actual",
            ):
                if perfil_estudiante.get(clave) is not None:
                    datos[clave] = perfil_estudiante[clave]
            if perfil_estudiante.get("cursos_inscritos"):
                datos["cursos_inscritos"] = list(perfil_estudiante["cursos_inscritos"])
            if perfil_estudiante.get("errores_frecuentes"):
                datos["errores_frecuentes"] = [
                    str(e).strip() for e in perfil_estudiante["errores_frecuentes"] if str(e).strip()
                ]
            diag = dict(perfil_estudiante.get("diagnostico") or {})
            for subclave in ("dominio_temas", "errores_detallados", "perfil_velocidad", "plan_estudio"):
                if perfil_estudiante.get(subclave) is not None and subclave not in diag:
                    diag[subclave] = perfil_estudiante[subclave]
            datos["diagnostico"] = diag
            if datos["total_intentos"] is None and diag.get("total_intentos") is not None:
                datos["total_intentos"] = diag["total_intentos"]

        return datos

    def _detectar_tema_en_texto(self, texto: str) -> Optional[Dict[str, Any]]:
        """Encuentra el tema más específico de la base pedagógica mencionado en un texto."""
        norm = _norm(texto)
        if not norm:
            return None
        for tema in TEMAS_PEDAGOGICOS:
            for patron in tema["keywords"]:
                if re.search(patron, norm):
                    return tema
        for tema in TEMAS_PEDAGOGICOS:
            if _norm(tema["nombre"]) in norm:
                return tema
        return None

    def _tema_mas_debil_en_kb(self, perfil: Dict) -> Optional[Dict[str, Any]]:
        """Busca si alguno de los temas débiles o errores del estudiante corresponde a la KB."""
        diag = perfil.get("diagnostico") or {}
        for item in diag.get("dominio_temas") or []:
            tema = self._detectar_tema_en_texto(f"{item.get('tema', '')} {item.get('materia', '')}")
            if tema:
                return tema
        for err in perfil.get("errores_frecuentes") or []:
            tema = self._detectar_tema_en_texto(err)
            if tema:
                return tema
        return None

    def _detectar_contexto_conversacion(
        self,
        historial: Optional[List[Dict[str, str]]],
        mensaje_actual: str,
    ) -> Dict[str, Any]:
        """Analiza los últimos 6 turnos previos para detectar tema activo y estado de ejercicio."""
        turnos = list(historial or [])
        # main.py persiste el mensaje actual antes de leer historial: lo omitimos si aparece al final.
        if turnos and turnos[-1].get("rol") == "user" and _norm(turnos[-1].get("mensaje", "")) == _norm(mensaje_actual):
            turnos = turnos[:-1]
        turnos = turnos[-6:]

        tema_activo: Optional[Dict[str, Any]] = None
        for item in reversed(turnos):
            encontrado = self._detectar_tema_en_texto(item.get("mensaje", ""))
            if encontrado:
                tema_activo = encontrado
                break

        ultimo_asistente = next(
            (item.get("mensaje", "") for item in reversed(turnos) if item.get("rol") == "assistant"),
            "",
        )
        ultimo_norm = _norm(ultimo_asistente)
        esperando_ejercicio = any(
            marca in ultimo_norm
            for marca in ("ejercicio rapido", "pide una 'pista'", "escribeme 'pista'", "intenta resolverlo")
        )
        ofrecio_ejemplo = "ejemplo" in ultimo_norm

        return {
            "tema_activo": tema_activo,
            "esperando_ejercicio": esperando_ejercicio,
            "ofrecio_ejemplo": ofrecio_ejemplo,
            "turnos_previos": len(turnos),
        }

    def _consejo_por_nivel(self, nivel_actual: Optional[str]) -> str:
        if nivel_actual == "avanzado":
            return "Como estás en nivel avanzado, te propongo practicar con casos complejos o ejercicios cronometrados."
        if nivel_actual == "intermedio":
            return "En tu nivel intermedio conviene combinar teoría con ejercicios de aplicación paso a paso."
        if nivel_actual == "principiante":
            return "Como estás en nivel principiante, empecemos con conceptos base y ejemplos guiados cortos."
        return "Si me indicas el tema o el ejercicio, lo resolvemos paso a paso."

    def _nota_personalizada_tema(self, texto_norm: str, tema: Dict[str, Any], perfil: Dict) -> str:
        """Agrega contexto personalizado si el tema coincide con errores frecuentes o temas débiles."""
        notas: List[str] = []
        errores = perfil.get("errores_frecuentes") or []
        tema_norm = _norm(tema["nombre"])

        coincidencia_error = None
        for err in errores:
            err_norm = _norm(err)
            if (
                err_norm in texto_norm
                or err_norm in tema_norm
                or tema_norm in err_norm
                or self._detectar_tema_en_texto(err) is tema
                or any(len(tok) >= 4 and tok in err_norm for tok in texto_norm.split())
            ):
                coincidencia_error = err
                break

        if coincidencia_error:
            notas.append(
                f"Además, veo que '{coincidencia_error}' aparece entre tus errores frecuentes, así que vale mucho la pena reforzarlo ahora."
            )

        dominio = (perfil.get("diagnostico") or {}).get("dominio_temas") or []
        for d in dominio:
            if self._detectar_tema_en_texto(f"{d.get('tema', '')} {d.get('materia', '')}") is tema:
                if d.get("estado") == "reforzar":
                    notas.append(
                        f"En tus registros llevas {d['promedio']:g}/100 en '{d['tema']}'; dominarlo subirá rápido tu promedio."
                    )
                break

        return (" " + " ".join(notas)) if notas else ""

    def _responder_plan_estudio(self, perfil: Dict) -> str:
        partes: List[str] = []
        nivel = perfil.get("nivel_actual")
        promedio = perfil.get("promedio")
        tendencia = perfil.get("tendencia")
        errores = perfil.get("errores_frecuentes") or []
        total_intentos = perfil.get("total_intentos")
        diag = perfil.get("diagnostico") or {}
        plan = diag.get("plan_estudio") or []

        if promedio is not None and (total_intentos is None or total_intentos > 0):
            linea = f"Tu promedio actual es {promedio:g}/100"
            if nivel:
                linea += f" (nivel {nivel})"
            if tendencia == "mejorando":
                linea += " y tu tendencia va mejorando."
            elif tendencia == "bajando":
                linea += " y en los últimos intentos bajó un poco, pero podemos remontarlo."
            elif tendencia == "estable":
                linea += " y te mantienes estable."
            else:
                linea += "."
            partes.append(linea)
        elif nivel:
            partes.append(f"Actualmente estás en nivel {nivel}.")

        if plan:
            pasos = [
                f"{idx + 1}. [{p['prioridad'].upper()}] {p['titulo']}: {p['accion']}"
                for idx, p in enumerate(plan[:3])
            ]
            partes.append("Tu plan de estudio priorizado:\n" + "\n".join(pasos))
            if errores and not any(errores[0].lower() in p.lower() for p in pasos):
                partes.append(f"Error más frecuente a vigilar: {', '.join(errores[:2])}.")
        elif errores:
            partes.append(
                f"Tus errores más frecuentes son: {', '.join(errores[:3])}. "
                f"Empieza repasando '{errores[0]}' con un ejemplo y un ejercicio guiado."
            )
        elif promedio is not None and promedio >= 85 and (total_intentos is None or total_intentos > 0):
            partes.append("No tienes errores recurrentes recientes; puedes avanzar a retos más exigentes.")
        else:
            partes.append("Aún no hay suficientes intentos para priorizar temas; completa una práctica o dime qué materia estás viendo.")

        partes.append(self._consejo_por_nivel(nivel))
        partes.append("Si quieres empezar ahora, pídeme un 'ejemplo' o un 'ejercicio'.")
        return " ".join(partes)

    def _responder_errores(self, perfil: Dict) -> str:
        diag = perfil.get("diagnostico") or {}
        err_det = diag.get("errores_detallados") or {}
        cronicos = err_det.get("cronicos") or []
        recientes = err_det.get("recientes") or []
        superados = err_det.get("superados") or []
        frecuentes = perfil.get("errores_frecuentes") or err_det.get("errores_frecuentes") or []
        vel = diag.get("perfil_velocidad") or {}

        partes: List[str] = []
        if cronicos:
            partes.append(
                f"Errores crónicos (repetidos en varios intentos): {', '.join(cronicos[:3])}. "
                f"Te conviene atacar primero '{cronicos[0]}'."
            )
        elif frecuentes:
            partes.append(
                f"Tus errores más frecuentes son: {', '.join(frecuentes[:3])}. "
                f"Empecemos corrigiendo '{frecuentes[0]}'."
            )
        elif recientes:
            partes.append(f"Errores recientes puntuales: {', '.join(recientes[:3])}.")
        else:
            partes.append("No registras errores frecuentes en tus intentos recientes.")

        if superados:
            partes.append(
                f"¡Buen avance! Ya superaste errores anteriores en: {', '.join(superados[:3])}."
            )

        if vel.get("perfil") in ("impulsivo", "bloqueado"):
            partes.append(f"Ritmo detectado ({vel.get('etiqueta', vel['perfil'])}): {vel.get('recomendacion', '')}")
        elif vel.get("perfil") and vel.get("perfil") != "sin_datos":
            partes.append(f"Tu ritmo de respuesta es '{vel.get('etiqueta', vel['perfil'])}' ({vel.get('tiempo_promedio_s')}s promedio).")

        tema_foco = (cronicos or frecuentes or recientes or [None])[0]
        if tema_foco:
            partes.append(f"Dime 'explícame {tema_foco}' o pídeme un 'ejercicio' para practicarlo ahora.")
        return " ".join(partes)

    def _responder_resumen_progreso(self, perfil: Dict, con_saludo: bool = False) -> str:
        partes: List[str] = []
        nombre = perfil.get("nombre")
        if con_saludo:
            partes.append(f"¡Hola, {nombre}!" if nombre else "¡Hola!")

        nivel = perfil.get("nivel_actual")
        promedio = perfil.get("promedio")
        tendencia = perfil.get("tendencia")
        racha = perfil.get("racha_dias")
        total_intentos = perfil.get("total_intentos")
        errores = perfil.get("errores_frecuentes") or []
        diag = perfil.get("diagnostico") or {}
        dominio = diag.get("dominio_temas") or []
        plan = diag.get("plan_estudio") or []

        if promedio is not None and (total_intentos is None or total_intentos > 0):
            resumen = f"Tu promedio es {promedio:g}/100"
            if nivel:
                resumen += f" (nivel {nivel})"
            if tendencia and tendencia != "inicial":
                resumen += f", tendencia {tendencia}"
            if racha:
                resumen += f" y racha de {racha} día(s)"
            partes.append(resumen + ".")
        elif nivel:
            partes.append(f"Estás en nivel {nivel} y listo para comenzar tus prácticas.")
        else:
            partes.append("Soy tu tutor académico para SQL, Python, POO, Redes, Algoritmos, Matemática y más.")

        if dominio:
            fuerte = dominio[-1]
            debil = dominio[0]
            if fuerte["promedio"] >= 75:
                partes.append(f"Tu punto más fuerte es '{fuerte['tema']}' ({fuerte['promedio']:g}/100).")
            if debil["promedio"] < 75:
                partes.append(f"Tu prioridad #1 para mejorar es '{debil['tema']}' ({debil['promedio']:g}/100).")
        elif plan:
            partes.append(f"Prioridad #1 ahora: {plan[0]['titulo']}.")
        elif errores:
            partes.append(f"Conviene reforzar '{errores[0]}', que aparece entre tus errores frecuentes.")

        partes.append(
            "Puedes preguntarme por cualquier tema (ej. 'explícame JOIN', 'Python', 'POO'), "
            "o escribir 'mi plan', 'mis errores', 'ejemplo' o 'ejercicio'."
        )
        return " ".join(partes)

    def _rule_based_chat_response(
        self,
        mensaje_usuario: str,
        historial: Optional[List[Dict[str, str]]],
        contexto_estudiante: Optional[str],
        perfil_estudiante: Optional[Dict] = None,
    ) -> Dict[str, str]:
        texto = (mensaje_usuario or "").strip()
        if not texto:
            return {
                "respuesta": "Escribe una duda corta, por ejemplo: 'Explícame JOIN', 'Dame un ejemplo de Python' o '¿Qué debo estudiar?'.",
                "fuente": "reglas",
            }

        texto_norm = _norm(texto)
        perfil = self._extraer_perfil_contexto(contexto_estudiante, perfil_estudiante)
        conv = self._detectar_contexto_conversacion(historial, texto)
        tema_en_mensaje = self._detectar_tema_en_texto(texto)
        tema_activo = tema_en_mensaje or conv["tema_activo"] or self._tema_mas_debil_en_kb(perfil)
        seccion_actual = normalizar_seccion(perfil.get("seccion_actual"), rol="estudiante")

        # 0. Ayuda sobre la pantalla actual o pestañas de la plataforma (sin interferir con tutoría académica)
        if tema_en_mensaje is None and self._es_consulta_pantalla_actual(texto_norm):
            return {
                "respuesta": self._responder_modulo_plataforma(
                    seccion_actual, perfil, rol="estudiante", es_pantalla_actual=True
                ),
                "fuente": "reglas",
            }

        if tema_en_mensaje is None:
            modulo_est = self._detectar_modulo_plataforma(texto_norm, rol="estudiante")
            if modulo_est is not None:
                return {
                    "respuesta": self._responder_modulo_plataforma(
                        modulo_est, perfil, rol="estudiante"
                    ),
                    "fuente": "reglas",
                }

        # 1. Pista para ejercicio activo
        if any(p in texto_norm for p in ("pista", "ayuda con el ejercicio", "dame una pista", "una pista")):
            if tema_activo:
                return {
                    "respuesta": (
                        f"Pista ({tema_activo['nombre']}): {tema_activo['ejercicio']['pista']} "
                        "Intenta responder con eso, o escríbeme 'solución' si quieres ver el desarrollo completo."
                    ),
                    "fuente": "reglas",
                }
            return {
                "respuesta": "Dime primero de qué tema quieres el ejercicio (por ejemplo SQL JOIN, Python o Ecuaciones) y luego te doy pistas paso a paso.",
                "fuente": "reglas",
            }

        # 2. Solución para ejercicio activo
        if any(
            p in texto_norm
            for p in ("solucion", "dime la respuesta", "cual es la respuesta", "como se resuelve", "me rindo", "ver respuesta")
        ) or texto_norm in ("respuesta", "la respuesta"):
            if tema_activo:
                return {
                    "respuesta": (
                        f"Solución ({tema_activo['nombre']}):\n{tema_activo['ejercicio']['solucion']}\n"
                        f"{tema_activo['errores_comunes']} "
                        "¿Quieres practicar otro tema o revisar 'mi plan'?"
                    ),
                    "fuente": "reglas",
                }
            return {
                "respuesta": "Todavía no tenemos un ejercicio activo. Escríbeme un tema o 'ponme un ejercicio' y luego te muestro la solución paso a paso.",
                "fuente": "reglas",
            }

        # 3. Pedir ejemplo concreto (soporta follow-up "sí" si se ofreció un ejemplo)
        pide_ejemplo = (
            any(p in texto_norm for p in ("ejemplo", "como se aplica", "muestrame uno", "muestrame un", "caso practico"))
            or (conv["ofrecio_ejemplo"] and texto_norm in ("si", "dale", "claro", "ok", "va", "por favor", "si por favor"))
        )
        if pide_ejemplo:
            if tema_activo:
                return {
                    "respuesta": (
                        f"Ejemplo aplicado de {tema_activo['nombre']}:\n{tema_activo['ejemplo']}\n"
                        "¿Te animas a probar un 'ejercicio' corto sobre este tema?"
                    ),
                    "fuente": "reglas",
                }
            return {
                "respuesta": "Con gusto te doy un ejemplo. Dime sobre qué tema: SQL JOIN, Normalización, Python, POO, Algoritmos, Redes o Ecuaciones.",
                "fuente": "reglas",
            }

        # 4. Pedir ejercicio de práctica
        if any(
            p in texto_norm
            for p in ("ejercicio", "preguntame", "ponme uno", "ponme un", "quiz", "reto", "practiquemos", "quiero practicar")
        ):
            if tema_activo:
                return {
                    "respuesta": (
                        f"Ejercicio rápido ({tema_activo['nombre']}): {tema_activo['ejercicio']['consigna']}\n"
                        "Intenta resolverlo aquí, o escríbeme 'pista' o 'solución'."
                    ),
                    "fuente": "reglas",
                }
            return {
                "respuesta": "Elige un tema para el ejercicio (por ejemplo: 'ejercicio de SQL JOIN', 'ejercicio de Python' o 'ejercicio de Ecuaciones').",
                "fuente": "reglas",
            }

        # 5. Simplificar / explicar de otra forma (cuando NO nombra un tema nuevo)
        if tema_en_mensaje is None and any(
            p in texto_norm
            for p in ("no entendi", "no comprendi", "mas facil", "explica mejor", "otra forma", "con otras palabras", "mas simple", "sencillo")
        ):
            if tema_activo:
                return {
                    "respuesta": (
                        f"Te lo explico más simple ({tema_activo['nombre']}): {tema_activo['analogia']} "
                        f"{tema_activo['errores_comunes']} "
                        "Si quieres, ahora pídeme un 'ejemplo' concreto o un 'ejercicio'."
                    ),
                    "fuente": "reglas",
                }
            return {
                "respuesta": "Dime qué tema o paso exacto te confundió (por ejemplo JOIN, Python, POO o Ecuaciones) y te lo explico con una analogía sencilla.",
                "fuente": "reglas",
            }

        # 6. Plan de estudio / qué repasar
        if any(
            p in texto_norm
            for p in (
                "que estudio", "que debo", "que practico", "que repaso", "mi plan", "plan de estudio",
                "por donde empiezo", "recomienda", "recomendacion", "ruta de estudio",
            )
        ):
            return {
                "respuesta": self._responder_plan_estudio(perfil),
                "fuente": "reglas",
            }

        # 7. Errores y debilidades
        if any(
            p in texto_norm
            for p in ("mis errores", "en que fallo", "debilidades", "por que saco baja", "donde me equivoco", "errores frecuentes")
        ):
            return {
                "respuesta": self._responder_errores(perfil),
                "fuente": "reglas",
            }

        # 8. Progreso / resumen / saludo
        if any(
            p in texto_norm
            for p in ("como voy", "mi progreso", "mi promedio", "mi nivel", "resumen", "estadisticas")
        ):
            return {
                "respuesta": self._responder_resumen_progreso(perfil, con_saludo=False),
                "fuente": "reglas",
            }

        es_saludo = bool(
            re.match(r"^(hola|buenas|buenos dias|buenas tardes|buenas noches|hey|saludos)\b", texto_norm)
        ) and len(texto_norm.split()) <= 5 and tema_en_mensaje is None
        if es_saludo:
            return {
                "respuesta": self._responder_resumen_progreso(perfil, con_saludo=True),
                "fuente": "reglas",
            }

        # 9. Consulta de tema específico en KB pedagógica
        if tema_en_mensaje is not None:
            nota = self._nota_personalizada_tema(texto_norm, tema_en_mensaje, perfil)
            return {
                "respuesta": (
                    f"{tema_en_mensaje['nombre']}: {tema_en_mensaje['explicacion']} "
                    f"{tema_en_mensaje['errores_comunes']}"
                    f"{nota} "
                    "¿Quieres que te dé un 'ejemplo' concreto o prefieres un 'ejercicio' rápido?"
                ),
                "fuente": "reglas",
            }

        # 10. Coincidencia con un tema propio del estudiante (dominio_temas o errores_frecuentes fuera de la KB)
        diag = perfil.get("diagnostico") or {}
        for d in diag.get("dominio_temas") or []:
            t_norm = _norm(d.get("tema", ""))
            if t_norm and len(t_norm) >= 3 and t_norm in texto_norm:
                etq_tema = _etiqueta_tema_con_materia(d.get("tema"), d.get("materia"))
                return {
                    "respuesta": (
                        f"En '{etq_tema}' llevas un promedio de {d['promedio']:g}/100 "
                        f"en {d['intentos']} intento(s) (estado: {d['estado']}). "
                        "Cuéntame qué concepto o paso específico te está costando en ese tema y lo desglosamos juntos paso a paso."
                    ),
                    "fuente": "reglas",
                }

        for err in perfil.get("errores_frecuentes") or []:
            e_norm = _norm(err)
            if e_norm and len(e_norm) >= 3 and e_norm in texto_norm:
                return {
                    "respuesta": (
                        f"'{err}' aparece entre tus errores frecuentes. "
                        "Compárteme el ejercicio o el paso exacto donde aparece ese error y lo corregimos paso a paso."
                    ),
                    "fuente": "reglas",
                }

        if "repasar" in texto_norm or "estudi" in texto_norm or "practic" in texto_norm:
            return {
                "respuesta": self._responder_plan_estudio(perfil),
                "fuente": "reglas",
            }

        # 10b. Seguimiento paso a paso / guía de pantalla para estudiante (antes de heurística de ejercicio)
        if tema_en_mensaje is None and self._es_seguimiento_modulo(texto_norm):
            ultimo_user = next(
                (
                    item.get("mensaje", "")
                    for item in reversed(historial or [])
                    if item.get("rol") == "user" and _norm(item.get("mensaje", "")) != texto_norm
                ),
                "",
            )
            tema_ultimo_user = self._detectar_tema_en_texto(ultimo_user) if ultimo_user else None
            mod_ultimo_user = (
                self._detectar_modulo_plataforma(_norm(ultimo_user), rol="estudiante")
                if ultimo_user and tema_ultimo_user is None
                else None
            )
            if seccion_actual == "chat" and tema_ultimo_user is not None and mod_ultimo_user is None:
                return {
                    "respuesta": (
                        f"Paso a paso sobre **{tema_ultimo_user['nombre']}**:\n"
                        f"1) Concepto clave: {tema_ultimo_user['explicacion']}\n"
                        f"2) Analogía rápida: {tema_ultimo_user['analogia']}\n"
                        f"3) Ejemplo aplicado:\n{tema_ultimo_user['ejemplo']}\n"
                        f"4) Error a evitar: {tema_ultimo_user['errores_comunes']}\n"
                        "Si quieres practicarlo ahora, escribe 'ejercicio'."
                    ),
                    "fuente": "reglas",
                }

            mod_hist = self._detectar_modulo_en_historial(historial, texto, rol="estudiante")
            if mod_hist is not None:
                return {
                    "respuesta": self._responder_modulo_plataforma(
                        mod_hist, perfil, rol="estudiante", solo_pasos=True
                    ),
                    "fuente": "reglas",
                }

            if seccion_actual == "chat" and conv["tema_activo"] is not None:
                t_act = conv["tema_activo"]
                return {
                    "respuesta": (
                        f"Paso a paso sobre **{t_act['nombre']}**:\n"
                        f"1) Concepto clave: {t_act['explicacion']}\n"
                        f"2) Analogía rápida: {t_act['analogia']}\n"
                        f"3) Ejemplo aplicado:\n{t_act['ejemplo']}\n"
                        f"4) Error a evitar: {t_act['errores_comunes']}\n"
                        "Si quieres practicarlo ahora, escribe 'ejercicio'."
                    ),
                    "fuente": "reglas",
                }

            modulo_destino = normalizar_seccion(seccion_actual, rol="estudiante")
            return {
                "respuesta": self._responder_modulo_plataforma(
                    modulo_destino, perfil, rol="estudiante", solo_pasos=True
                ),
                "fuente": "reglas",
            }

        # 11. Estudiante respondiendo a un ejercicio recién planteado
        if conv["esperando_ejercicio"] and conv["tema_activo"] is not None:
            t_act = conv["tema_activo"]
            return {
                "respuesta": (
                    f"¡Buen intento en {t_act['nombre']}! Para autoevaluar tu respuesta, revisa esta regla clave: "
                    f"{t_act['errores_comunes']} "
                    "Escríbeme 'solución' para comparar paso a paso o 'pista' si quieres ajustarla primero."
                ),
                "fuente": "reglas",
            }

        # 12. Fallback pedagógico con andamiaje activo (Feynman / active recall)
        plan = diag.get("plan_estudio") or []
        foco_extra = ""
        if plan:
            foco_extra = f" Si quieres enfocarte en tu prioridad #1, podemos trabajar '{plan[0]['tema']}'."
        elif perfil.get("errores_frecuentes"):
            foco_extra = f" Si quieres, podemos empezar por tu error más frecuente: '{perfil['errores_frecuentes'][0]}'."

        return {
            "respuesta": (
                "Para ayudarte mejor sin adivinar, hagámoslo paso a paso: "
                "1) Dime el tema o materia concreta, y 2) cuéntame hasta qué paso llegaste o qué parte te trabó."
                f"{foco_extra} "
                "También puedes escribir 'mi plan', 'mis errores', o preguntar por SQL JOIN, Normalización, Python, POO, Algoritmos, Redes o Ecuaciones."
            ),
            "fuente": "reglas",
        }

    def _parse_json_like(self, raw_text: str) -> Optional[Dict[str, str]]:
        parsed = self._parse_json_fields(raw_text, ("mensaje", "recomendacion"))
        if not parsed:
            return None

        return {
            "mensaje": parsed["mensaje"].strip(),
            "recomendacion": parsed["recomendacion"].strip(),
        }

    def _parse_json_fields(self, raw_text: str, required_keys: tuple[str, ...]) -> Optional[Dict[str, str]]:
        import json

        txt = (raw_text or "").strip()
        if not txt:
            self._log_failure("empty_response")
            return None

        start = txt.find("{")
        end = txt.rfind("}")
        if start == -1 or end == -1 or end <= start:
            self._log_failure("invalid_json")
            return None

        try:
            data = json.loads(txt[start : end + 1])
        except Exception as exc:
            self._log_failure("request_or_parse", exc)
            return None

        if not isinstance(data, dict):
            self._log_failure("invalid_object")
            return None

        parsed: Dict[str, str] = {}
        for key in required_keys:
            value = data.get(key)
            if not isinstance(value, str) or not value.strip():
                self._log_failure("invalid_field")
                return None
            parsed[key] = value.strip()

        return parsed

    def _call_openai_sdk(
        self,
        prompt: str,
        api_key: str,
        base_url: Optional[str] = None,
        system_prompt: Optional[str] = None,
    ) -> Optional[str]:
        """Logica comun a OpenAI y a cualquier proveedor compatible (solo cambia base_url)."""
        if not api_key:
            self._log_failure("missing_api_key")
            return None

        try:
            from openai import OpenAI
        except Exception as exc:
            self._log_failure("request_or_parse", exc)
            return None

        system_content = system_prompt or self._system_prompt_con_formato(modo="chat")
        try:
            client = (
                OpenAI(api_key=api_key, base_url=base_url, timeout=DEFAULT_HTTP_TIMEOUT)
                if base_url
                else OpenAI(api_key=api_key, timeout=DEFAULT_HTTP_TIMEOUT)
            )
            result = client.chat.completions.create(
                model=self.model,
                temperature=0.3,
                messages=[
                    {
                        "role": "system",
                        "content": system_content,
                    },
                    {"role": "user", "content": prompt},
                ],
            )
            text = result.choices[0].message.content if result.choices else ""
            return text or ""
        except Exception as exc:
            self._log_failure("request_or_parse", exc)
            return None

    def _generate_openai(self, prompt: str) -> Optional[Dict[str, str]]:
        text = self._call_openai_sdk(
            prompt,
            self.openai_api_key,
            system_prompt=self._system_prompt_con_formato(modo="feedback"),
        )
        if text is None:
            return None
        return self._parse_json_like(text)

    def _generate_openai_compatible(self, prompt: str) -> Optional[Dict[str, str]]:
        text = self._call_openai_sdk(
            prompt,
            self.ai_api_key,
            base_url=self.base_url,
            system_prompt=self._system_prompt_con_formato(modo="feedback"),
        )
        if text is None:
            return None
        return self._parse_json_like(text)

    def _generate_anthropic(self, prompt: str) -> Optional[Dict[str, str]]:
        if not self.anthropic_api_key:
            self._log_failure("missing_api_key")
            return None

        try:
            import anthropic
        except Exception as exc:
            self._log_failure("request_or_parse", exc)
            return None

        try:
            client = anthropic.Anthropic(api_key=self.anthropic_api_key, timeout=DEFAULT_HTTP_TIMEOUT)
            result = client.messages.create(
                model=self.model,
                max_tokens=320,
                temperature=0.3,
                system=self._system_prompt_con_formato(modo="feedback"),
                messages=[{"role": "user", "content": prompt}],
            )
            text = ""
            if result.content:
                for part in result.content:
                    if getattr(part, "type", "") == "text":
                        text += getattr(part, "text", "")
            return self._parse_json_like(text)
        except Exception as exc:
            self._log_failure("request_or_parse", exc)
            return None

    def _generate_gemini(self, prompt: str) -> Optional[Dict[str, str]]:
        if not self.gemini_api_key:
            self._log_failure("missing_api_key")
            return None

        import json
        from urllib import error, request

        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self.model}:generateContent"
        )
        payload = {
            "systemInstruction": {
                "parts": [
                    {"text": self._system_prompt_con_formato(modo="feedback")}
                ],
            },
            "contents": [
                {
                    "role": "user",
                    "parts": [
                        {"text": prompt}
                    ],
                }
            ],
            "generationConfig": {
                "temperature": 0.3,
                "maxOutputTokens": 320,
            },
        }

        req = request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "x-goog-api-key": self.gemini_api_key,
            },
            method="POST",
        )

        try:
            with request.urlopen(req, timeout=DEFAULT_HTTP_TIMEOUT) as response:
                body = response.read().decode("utf-8")
        except error.URLError as exc:
            self._log_failure("network", exc)
            return None
        except Exception as exc:
            self._log_failure("request_or_parse", exc)
            return None

        try:
            data = json.loads(body)
        except Exception as exc:
            self._log_failure("request_or_parse", exc)
            return None

        candidates = data.get("candidates") if isinstance(data, dict) else None
        if not isinstance(candidates, list) or not candidates:
            self._log_failure("missing_candidates")
            return None

        content = candidates[0].get("content") if isinstance(candidates[0], dict) else None
        parts = content.get("parts") if isinstance(content, dict) else None
        text = ""
        if isinstance(parts, list):
            for part in parts:
                if isinstance(part, dict):
                    text += str(part.get("text", ""))

        return self._parse_json_like(text)

    def _generate_chat_openai(self, prompt: str) -> Optional[Dict[str, str]]:
        text = self._call_openai_sdk(
            prompt,
            self.openai_api_key,
            system_prompt=self._system_prompt_con_formato(modo="chat"),
        )
        if text is None:
            return None
        return self._parse_json_fields(text, ("respuesta",))

    def _generate_chat_openai_compatible(self, prompt: str) -> Optional[Dict[str, str]]:
        text = self._call_openai_sdk(
            prompt,
            self.ai_api_key,
            base_url=self.base_url,
            system_prompt=self._system_prompt_con_formato(modo="chat"),
        )
        if text is None:
            return None
        return self._parse_json_fields(text, ("respuesta",))

    def _generate_chat_anthropic(self, prompt: str) -> Optional[Dict[str, str]]:
        if not self.anthropic_api_key:
            self._log_failure("missing_api_key")
            return None

        try:
            import anthropic
        except Exception as exc:
            self._log_failure("request_or_parse", exc)
            return None

        try:
            client = anthropic.Anthropic(api_key=self.anthropic_api_key, timeout=DEFAULT_HTTP_TIMEOUT)
            result = client.messages.create(
                model=self.model,
                max_tokens=512,
                temperature=0.3,
                system=self._system_prompt_con_formato(modo="chat"),
                messages=[{"role": "user", "content": prompt}],
            )
            text = ""
            if result.content:
                for part in result.content:
                    if getattr(part, "type", "") == "text":
                        text += getattr(part, "text", "")
            data = self._parse_json_fields(text, ("respuesta",))
            if data:
                return data
            return None
        except Exception as exc:
            self._log_failure("request_or_parse", exc)
            return None

    def _generate_chat_gemini(self, prompt: str) -> Optional[Dict[str, str]]:
        if not self.gemini_api_key:
            self._log_failure("missing_api_key")
            return None

        import json
        from urllib import error, request

        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self.model}:generateContent"
        )
        payload = {
            "systemInstruction": {
                "parts": [
                    {"text": self._system_prompt_con_formato(modo="chat")}
                ],
            },
            "contents": [
                {
                    "role": "user",
                    "parts": [{"text": prompt}],
                }
            ],
            "generationConfig": {
                "temperature": 0.3,
                "maxOutputTokens": 512,
            },
        }

        req = request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "x-goog-api-key": self.gemini_api_key,
            },
            method="POST",
        )

        try:
            with request.urlopen(req, timeout=DEFAULT_HTTP_TIMEOUT) as response:
                body = response.read().decode("utf-8")
        except error.URLError as exc:
            self._log_failure("network", exc)
            return None
        except Exception as exc:
            self._log_failure("request_or_parse", exc)
            return None

        try:
            data = json.loads(body)
        except Exception as exc:
            self._log_failure("request_or_parse", exc)
            return None

        candidates = data.get("candidates") if isinstance(data, dict) else None
        if not isinstance(candidates, list) or not candidates:
            self._log_failure("missing_candidates")
            return None

        content = candidates[0].get("content") if isinstance(candidates[0], dict) else None
        parts = content.get("parts") if isinstance(content, dict) else None
        text = ""
        if isinstance(parts, list):
            for part in parts:
                if isinstance(part, dict):
                    text += str(part.get("text", ""))

        data = self._parse_json_fields(text, ("respuesta",))
        if data:
            return data
        return None

    def _generate_ollama(
        self,
        prompt: str,
        required_keys: tuple[str, ...] = ("mensaje", "recomendacion"),
        modo: Optional[str] = None,
    ) -> Optional[Dict[str, str]]:
        import json
        from urllib import request

        modo_efectivo = modo or ("feedback" if "mensaje" in required_keys else "chat")
        payload = {
            "model": self.model,
            "system": self._system_prompt_con_formato(modo=modo_efectivo),
            "prompt": prompt,
            "stream": False,
            "format": "json",
            "options": {"temperature": 0.3, "num_predict": 512 if modo_efectivo == "chat" else 320},
        }
        try:
            req = request.Request(
                f"{self.ollama_base_url}/api/generate",
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with request.urlopen(req, timeout=DEFAULT_HTTP_TIMEOUT) as response:
                data = json.loads(response.read().decode("utf-8"))
            if not isinstance(data, dict) or not isinstance(data.get("response"), str):
                self._log_failure("invalid_ollama_response")
                return None
            return self._parse_json_fields(data["response"], required_keys)
        except Exception as exc:
            self._log_failure("request_or_parse", exc)
            return None

    def _generate_chat_ollama(self, prompt: str) -> Optional[Dict[str, str]]:
        return self._generate_ollama(prompt, ("respuesta",), modo="chat")

    def _call_chat_provider(self, prompt: str) -> Optional[Dict[str, str]]:
        if self.provider == "openai":
            return self._generate_chat_openai(prompt)
        if self.provider == "openai_compatible":
            return self._generate_chat_openai_compatible(prompt)
        if self.provider == "anthropic":
            return self._generate_chat_anthropic(prompt)
        if self.provider == "gemini":
            return self._generate_chat_gemini(prompt)
        if self.provider == "local_ollama":
            return self._generate_chat_ollama(prompt)
        self._log_failure("unsupported_provider")
        return None

    def _formatear_historial(self, historial: Optional[List[Dict[str, str]]]) -> str:
        if not historial:
            return "sin historial"
        return "\n".join(
            f"- {item.get('rol', 'user')}: {item.get('mensaje', '')}"
            for item in historial[-6:]
        )

    def _es_consulta_pantalla_actual(self, texto_norm: str) -> bool:
        frases = (
            "que es esto", "que puedo hacer aqui", "que puedo hacer aca",
            "que hago aqui", "que hago aca", "que hay aqui", "que hay aca",
            "ayuda en esta pantalla", "ayuda aqui", "ayuda aca",
            "esta pestana", "esta seccion", "esta vista", "esta pantalla",
            "donde estoy", "explicame esta", "como uso esto",
            "como funciona esto", "para que sirve esto", "para que es esto",
            "guia de esta", "que hace esta vista", "que hace esta pantalla",
        )
        return any(f in texto_norm for f in frases)

    def _es_peticion_generar_preguntas(self, texto_norm: str) -> bool:
        # Si pregunta cómo crear un cuestionario en la plataforma (sin pedir reactivos/preguntas), es guía del módulo.
        if re.search(r"\bcomo\s+(creo|crear|hago|hacer|armo|armar|uso|usar)\s+(un\s+)?(cuestionario|quiz)\b", texto_norm):
            if "pregunta" not in texto_norm and "reactivo" not in texto_norm:
                return False

        pide_accion = bool(
            re.search(
                r"\b(genera(r|me)?|crea(r|me)?|redacta(r|me)?|arma(r|me)?|sugiere(me)?|"
                r"dame|haz(me)?|escribe(me)?|inventa(r|me)?|propon(me|er)?|necesito)\b",
                texto_norm,
            )
        )
        menciona_reactivos = any(
            k in texto_norm
            for k in ("pregunta", "reactivo", "opcion multiple", "examen", "evaluar", "test de", "quiz")
        )
        if pide_accion and menciona_reactivos:
            return True
        if any(
            k in texto_norm
            for k in (
                "ideas de preguntas", "ideas para evaluar", "borrador de preguntas",
                "preguntas de ", "preguntas sobre ", "preguntas para ",
                "reactivos de ", "reactivos sobre ", "crear examen", "test de ",
            )
        ):
            return True
        if re.search(r"\b\d+\s+preguntas?\b", texto_norm):
            return True
        return False

    def _es_seguimiento_modulo(self, texto_norm: str) -> bool:
        if len(texto_norm.split()) > 10:
            return False
        frases = (
            "como creo uno", "como creo una", "como lo creo", "como la creo",
            "como lo hago", "como se hace", "como se usa", "como empiezo",
            "paso a paso", "dame un ejemplo", "cuentame mas", "mas detalles",
            "y como funciona", "como funciona", "como se crea", "y que mas",
        )
        return any(f in texto_norm for f in frases)

    def _detectar_modulo_plataforma(self, texto_norm: str, rol: str) -> Optional[str]:
        rol_norm = (rol or "docente").strip().lower()

        # 0. Patrón genérico para consultas sobre cualquier módulo por su título o alias
        #    ("¿Qué puedo hacer en <X>?", "¿Qué hay en <X>?", "¿Para qué sirve <X>?", "¿Cómo funciona <X>?", "Sobre <X>", "Ayuda en <X>")
        m_generico = re.search(
            r"(?:que puedo hacer en|que hay en|que es|que incluye|para que sirven?|como funcionan?|sobre|ayuda (?:en|con|de|sobre))\s+"
            r"(?:el\s+|la\s+|los\s+|las\s+)?(?:pestana\s+|seccion\s+|vista\s+|modulo\s+)?([^?!.,;:/]+)",
            texto_norm,
        )
        if m_generico:
            objetivo = m_generico.group(1).strip()
            if rol_norm == "estudiante":
                alias_por_modulo = (
                    ("unirse", ("unirse a un juego", "unirme a un juego", "unirse al juego", "unirse", "unirme", "juego en vivo", "juego")),
                    ("mis_cursos", ("mis cursos", "cursos", "inscripcion")),
                    ("progreso", ("mi progreso", "progreso")),
                    ("estudiante", ("registrar un intento", "registrar intento", "intento manual", "estudiante")),
                    ("chat", ("tutor conversacional", "tutor", "chat")),
                )
            else:
                alias_por_modulo = (
                    ("cuestionarios", ("estudio de cuestionarios", "cuestionarios", "cuestionario", "quiz", "quizzes")),
                    ("integraciones", ("integraciones", "integracion", "webhooks", "webhook")),
                    ("moderacion", ("moderacion de apodos", "moderacion", "palabras prohibidas")),
                    ("historial", ("historial de juegos", "historial de partidas", "historial")),
                    ("juego", ("juego en vivo", "juegos en vivo", "consola de lanzamiento", "sala en vivo", "juego")),
                    ("carga", ("importar notas", "carga masiva", "carga")),
                    ("admin", ("administracion", "panel de administracion", "panel admin", "admin")),
                    ("periodos", ("periodos academicos", "periodos", "periodo")),
                    ("cursos", ("gestion de cursos", "cursos", "curso")),
                    ("docente", ("panel docente", "panel", "docente", "dashboard")),
                )
            for clave_mod, aliases in alias_por_modulo:
                if any(
                    objetivo == alias or re.match(rf"^{re.escape(alias)}\b", objetivo)
                    for alias in aliases
                ):
                    return clave_mod

        if rol_norm == "estudiante":
            if any(
                k in texto_norm
                for k in (
                    "unirme a un juego", "unirse a un juego", "unirse al juego", "como me uno",
                    "unirme al juego", "entrar a un juego", "donde pongo el pin",
                    "ingresar pin", "como entro a una partida", "como juego en vivo",
                )
            ):
                return "unirse"
            if any(
                k in texto_norm
                for k in (
                    "mis cursos", "como me inscribo", "inscribirme",
                    "codigo de inscripcion", "codigo del curso", "matricularme",
                )
            ):
                return "mis_cursos"
            if any(
                k in texto_norm
                for k in (
                    "que veo en mi progreso", "que puedo hacer en mi progreso",
                    "para que sirve mi progreso", "como funciona mi progreso",
                    "que hay en mi progreso", "pestana mi progreso", "seccion mi progreso",
                )
            ):
                return "progreso"
            if any(
                k in texto_norm
                for k in (
                    "registrar un intento", "registrar intento", "intento manual",
                    "como registro un intento", "donde registro un intento", "subir intento",
                )
            ):
                return "estudiante"
            if any(
                k in texto_norm
                for k in (
                    "como funciona el chat", "como funciona el tutor", "para que sirve el chat",
                    "que puedes hacer", "que puedo hacer en chat", "en chat",
                )
            ):
                return "chat"
            return None

        # Roles docente / admin
        if re.search(r"\bcuestionarios?\b", texto_norm) or any(
            k in texto_norm for k in ("estudio de cuestionarios", "banco de preguntas", "lo de quiz", "que es quiz")
        ):
            return "cuestionarios"

        if re.search(r"\bintegracion(es)?\b", texto_norm) or any(
            k in texto_norm
            for k in (
                "webhook", "quizizz", "classcraft", "token de servicio",
                "tokens de servicio", "token de integracion", "conectar kahoot",
            )
        ):
            return "integraciones"

        if any(
            k in texto_norm
            for k in ("palabras prohibidas", "moderacion", "moderar apodos", "apodos prohibidos", "bloquear apodos")
        ):
            return "moderacion"

        if re.search(r"\bhistorial\b", texto_norm) or any(
            k in texto_norm
            for k in (
                "partidas pasadas", "juegos pasados", "partidas anteriores",
                "juegos anteriores", "partidas recientes", "ultimas partidas",
                "historial de juegos", "historial de partidas",
                "post-partida", "post partida", "distractor dominante",
            )
        ):
            return "historial"

        if any(
            k in texto_norm
            for k in (
                "juego en vivo", "juegos en vivo", "lanzar un juego", "lanzar juego",
                "lanzar una partida", "lanzar partida", "crear una sala", "crear sala",
                "consola de lanzamiento", "tipo kahoot", "kahoot propio", "sala en vivo",
                "unirse por pin", "como funciona el pin",
                "como se unen", "se unen los estudiantes", "unirse al juego",
            )
        ) or (re.search(r"\bpin\b", texto_norm) and any(k in texto_norm for k in ("juego", "partida", "sala", "unir", "como"))):
            return "juego"

        if any(
            k in texto_norm
            for k in (
                "importar notas", "carga masiva", "subir notas", "cargar notas",
                "plantilla", "columnas", "plantilla excel", "notas en excel",
                "notas por excel", "importo notas",
            )
        ):
            return "carga"

        if re.search(r"\badministracion\b", texto_norm) or any(
            k in texto_norm
            for k in (
                "panel admin", "panel de admin", "pestana admin", "seccion admin",
                "subpestanas", "gestionar docentes", "crear docente", "crear cuenta de docente",
                "cambiar el prompt", "editar el prompt", "prompt base", "inteligencia artificial",
            )
        ):
            return "admin"

        if (
            re.search(r"\b(periodos?|ciclo lectivo|semestre)\b", texto_norm)
            and not any(k in texto_norm for k in ("alerta", "riesgo", "salud", "resumen"))
        ):
            return "periodos"

        if any(
            k in texto_norm
            for k in (
                "como creo un curso", "como crear un curso", "crear curso", "crear un curso",
                "que hay en cursos", "que puedo hacer en cursos", "para que sirve cursos",
                "como funciona cursos", "pestana cursos", "seccion cursos", "codigo de inscripcion",
                "cargo estudiantes", "cargar estudiantes", "estudiantes desde excel",
                "nomina", "nomina excel", "cedula ecuatoriana", "credenciales temporales",
                "archivar curso", "restablecer clave", "matricular", "matricular estudiantes",
                "como matriculo", "lo de cursos", "tema de cursos", "cursos que es",
            )
        ):
            return "cursos"

        if any(
            k in texto_norm
            for k in (
                "panel docente", "que hay en el panel", "para que sirve el panel",
                "como funciona el panel", "pestana panel", "vista panel",
            )
        ):
            return "docente"

        return None

    def _detectar_modulo_en_historial(
        self,
        historial: Optional[List[Dict[str, str]]],
        mensaje_actual: str,
        rol: str,
    ) -> Optional[str]:
        rol_norm = (rol or "docente").strip().lower()
        turnos = list(historial or [])
        if turnos and turnos[-1].get("rol") == "user" and _norm(turnos[-1].get("mensaje", "")) == _norm(mensaje_actual):
            turnos = turnos[:-1]
        for item in reversed(turnos[-4:]):
            rol_msg = (item.get("rol") or "").strip().lower()
            raw_msg = str(item.get("mensaje") or "")
            txt_norm = _norm(raw_msg)
            if not txt_norm:
                continue
            if rol_msg == "user":
                mod = self._detectar_modulo_plataforma(txt_norm, rol_norm)
                if mod:
                    return mod
            elif rol_msg == "assistant":
                primera_linea = _norm(raw_msg.splitlines()[0] if raw_msg.splitlines() else "")
                if not primera_linea:
                    continue
                for clave, info in GUIA_PLATAFORMA.items():
                    if rol_norm not in (info.get("roles") or []):
                        continue
                    titulo_norm = _norm(info["titulo"])
                    if any(
                        primera_linea.startswith(prefijo)
                        for prefijo in (
                            f"estas en **{titulo_norm}**",
                            f"paso a paso en **{titulo_norm}**",
                            f"modulo **{titulo_norm}**",
                            f"**{titulo_norm}**:",
                        )
                    ):
                        return clave
        return None

    def _resumen_vivo_modulo(self, modulo: str, ctx: Dict[str, Any], rol: str) -> List[str]:
        """Genera líneas con cifras reales en vivo del módulo solicitado."""
        lineas: List[str] = []
        cuest = ctx.get("cuestionarios_resumen") or {}
        juegos = ctx.get("juegos_resumen") or {}
        cursos_res = ctx.get("cursos_resumen") or {}
        periodos_res = ctx.get("periodos_resumen") or {}
        integ_res = ctx.get("integraciones_resumen") or {}
        ia = ctx.get("ia_status") or (self.get_status() if rol == "admin" else {})

        if modulo == "cuestionarios":
            if cuest:
                total = int(cuest.get("total") or 0)
                propios = int(cuest.get("propios") or 0)
                ejemplos = int(cuest.get("ejemplos") or 0)
                lbl_propios = "creados por usuarios" if rol == "admin" else "propios"
                lineas.append(
                    f"- En vivo ahora: {total} cuestionario(s) disponibles ({propios} {lbl_propios}, {ejemplos} de ejemplo del sistema)."
                )
                recientes = cuest.get("recientes") or []
                if recientes:
                    items = []
                    for c in recientes[:4]:
                        tag = " [ejemplo]" if c.get("es_ejemplo") else ""
                        mat = f" · {c['materia']}" if c.get("materia") else ""
                        items.append(f"'{c['titulo']}' ({c.get('total_preguntas', 0)} preg.{mat}{tag})")
                    lineas.append("- Disponibles ahora: " + "; ".join(items) + ".")
            else:
                lineas.append("- En vivo ahora: aún no hay cuestionarios cargados en este contexto.")

        elif modulo == "historial":
            if juegos:
                total = int(juegos.get("total") or 0)
                term = int(juegos.get("terminados") or 0)
                en_curso = int(juegos.get("en_curso") or 0)
                lineas.append(
                    f"- En vivo ahora: {total} partida(s) registradas ({term} terminadas, {en_curso} en curso)."
                )
                recientes = juegos.get("recientes") or []
                if recientes:
                    items = [
                        f"PIN {j['pin']} — '{j['titulo']}' ({j.get('participantes', 0)} part., {j.get('estado', '')})"
                        for j in recientes[:3]
                    ]
                    lineas.append("- Últimas partidas: " + "; ".join(items) + ".")
            else:
                lineas.append("- En vivo ahora: todavía no hay partidas registradas en el historial.")

        elif modulo == "juego":
            total_q = int(cuest.get("total") or 0) if cuest else 0
            en_curso = int(juegos.get("en_curso") or 0) if juegos else 0
            term = int(juegos.get("terminados") or 0) if juegos else 0
            c_act = int(cursos_res.get("activos") or ctx.get("cursos_activos") or len(ctx.get("cursos") or []))
            lineas.append(
                f"- En vivo ahora: {en_curso} sala(s) activa(s), {term} partida(s) terminada(s), "
                f"{total_q} cuestionario(s) listos para lanzar y {c_act} curso(s) activo(s)."
            )

        elif modulo == "cursos":
            c_act = int(cursos_res.get("activos") if cursos_res else (ctx.get("cursos_activos") or len(ctx.get("cursos") or [])))
            c_arch = int(cursos_res.get("archivados") or 0) if cursos_res else max(0, int(ctx.get("cursos_totales") or c_act) - c_act)
            vig = (
                periodos_res.get("vigente")
                or (ctx.get("periodo_vigente") or {}).get("nombre")
                or "sin período vigente"
            )
            lineas.append(
                f"- En vivo ahora: {c_act} curso(s) activo(s) y {c_arch} archivado(s). Período vigente: {vig}."
            )
            nombres = (cursos_res.get("nombres_recientes") or []) if cursos_res else [
                f"{c['nombre']}{' ' + c['paralelo'] if c.get('paralelo') else ''}".strip()
                for c in (ctx.get("cursos") or [])[:5]
            ]
            if nombres:
                lineas.append("- Cursos activos recientes: " + ", ".join(nombres[:5]) + ".")

        elif modulo == "carga":
            c_act = int(cursos_res.get("activos") if cursos_res else (ctx.get("cursos_activos") or len(ctx.get("cursos") or [])))
            total_est = int(ctx.get("total_estudiantes") or 0)
            lineas.append(
                f"- En vivo ahora: {total_est} estudiante(s) en alcance y {c_act} curso(s) activo(s) listos para recibir notas importadas."
            )

        elif modulo == "docente":
            total_est = int(ctx.get("total_estudiantes") or 0)
            evaluados = int(ctx.get("estudiantes_evaluados") or 0)
            prom = float(ctx.get("promedio_curso") if ctx.get("promedio_curso") is not None else (ctx.get("promedio_global") or 0.0))
            al_raw = ctx.get("alertas_globales") if rol == "admin" else None
            n_alertas = int(al_raw.get("total_alertas") or 0) if isinstance(al_raw, dict) else len(ctx.get("alertas") or [])
            dominio = ctx.get("dominio_temas") or ctx.get("temas_debiles_globales") or []
            lineas.append(
                f"- En vivo ahora: {evaluados}/{total_est} estudiante(s) evaluados, promedio {prom:g}/100 y {n_alertas} alerta(s) activas."
            )
            if dominio:
                peor = dominio[0]
                etq = _etiqueta_tema_limpia(peor.get("tema"), peor.get("materia"))
                lineas.append(
                    f"- Tema prioritario a reforzar: '{etq}' ({peor['promedio']:g}/100 en {peor['estudiantes']} est.)."
                )

        elif modulo == "admin":
            if rol == "admin":
                doc_act = int(ctx.get("docentes_activos") or 0)
                doc_tot = int(ctx.get("total_docentes") or 0)
                vig = (
                    periodos_res.get("vigente")
                    or (ctx.get("periodo_vigente") or {}).get("nombre")
                    or "sin vigente"
                )
                p_act = int(periodos_res.get("activos") if periodos_res else (ctx.get("periodos_activos") or 0))
                p_cer = int(periodos_res.get("cerrados") if periodos_res else (ctx.get("periodos_cerrados") or 0))
                prompt_lbl = "personalizado" if ia.get("ai_system_prompt_custom_activo") else "predeterminado"
                pal_proh = int(ctx.get("palabras_prohibidas") if ctx.get("palabras_prohibidas") is not None else (integ_res.get("palabras_prohibidas") or 0))
                hab = integ_res.get("habilitadas") or []
                tok_act = int(integ_res.get("tokens_activos") or 0)
                lineas.append(
                    f"- Estado en vivo: {doc_act}/{doc_tot} docentes activos | Período vigente: {vig} "
                    f"({p_act} activos, {p_cer} cerrados) | IA en modo '{ia.get('modo_actual', 'reglas')}' "
                    f"({ia.get('provider')}/{ia.get('model')}, prompt {prompt_lbl}) | "
                    f"{pal_proh} palabra(s) prohibida(s) | Integraciones activas: "
                    f"{', '.join(hab) if hab else 'ninguna'} ({tok_act} token(s) vigente(s))."
                )
            else:
                lineas.append(
                    "- Nota de permisos: la pestaña Administración solo es visible para cuentas con rol Administrador."
                )

        elif modulo == "periodos":
            vig = (
                periodos_res.get("vigente")
                or (ctx.get("periodo_vigente") or {}).get("nombre")
                or "Sin período vigente"
            )
            p_act = int(periodos_res.get("activos") if periodos_res else (ctx.get("periodos_activos") or 0))
            p_cer = int(periodos_res.get("cerrados") if periodos_res else (ctx.get("periodos_cerrados") or 0))
            lineas.append(
                f"- En vivo ahora: período vigente '{vig}' ({p_act} activo(s), {p_cer} cerrado(s))."
            )
            lista = periodos_res.get("lista") or []
            if lista:
                etqs = [
                    f"{p['nombre']} ({'vigente' if p.get('es_vigente') else ('activo' if p.get('activo') else 'cerrado')})"
                    for p in lista[:5]
                ]
                lineas.append("- Períodos registrados: " + ", ".join(etqs) + ".")

        elif modulo == "integraciones":
            if rol == "admin":
                hab = integ_res.get("habilitadas") or []
                tok_act = int(integ_res.get("tokens_activos") or 0)
                lineas.append(
                    f"- En vivo ahora: plataformas habilitadas: {', '.join(hab) if hab else 'ninguna (apagadas por defecto)'} | "
                    f"tokens de servicio activos: {tok_act}."
                )
            else:
                lineas.append(
                    "- Nota de permisos: las integraciones y tokens de servicio se habilitan exclusivamente desde Administración."
                )

        elif modulo == "moderacion":
            if rol == "admin":
                pal_proh = int(ctx.get("palabras_prohibidas") if ctx.get("palabras_prohibidas") is not None else (integ_res.get("palabras_prohibidas") or 0))
                lineas.append(f"- En vivo ahora: {pal_proh} palabra(s) prohibida(s) registradas para apodos.")
            else:
                lineas.append("- Nota de permisos: la lista de palabras prohibidas se administra desde el panel de Administración.")

        elif rol == "estudiante":
            if modulo in ("progreso", "estudiante"):
                prom = ctx.get("promedio")
                tot = ctx.get("total_intentos")
                racha = ctx.get("racha_dias")
                if prom is not None and (tot is None or tot > 0):
                    lineas.append(
                        f"- Tus datos ahora: promedio {prom:g}/100 en {tot or 0} intento(s), "
                        f"nivel {ctx.get('nivel_actual') or 'principiante'}, racha de {racha or 0} día(s)."
                    )
                else:
                    lineas.append("- Tus datos ahora: todavía no registras intentos evaluados; tu primer intento activará el diagnóstico.")
            elif modulo == "mis_cursos":
                cursos_est = ctx.get("cursos_inscritos") or []
                if cursos_est:
                    lineas.append(f"- Tus cursos activos ({len(cursos_est)}): " + ", ".join(str(c) for c in cursos_est[:5]) + ".")
                else:
                    lineas.append("- Aún no estás inscrito en ningún curso activo; pide a tu docente el código de 6 caracteres.")

        return lineas

    def _responder_modulo_plataforma(
        self,
        modulo: str,
        ctx: Dict[str, Any],
        rol: str,
        *,
        es_pantalla_actual: bool = False,
        solo_pasos: bool = False,
    ) -> str:
        clave = normalizar_seccion(modulo, rol)
        info = GUIA_PLATAFORMA.get(clave) or GUIA_PLATAFORMA["docente"]
        lineas: List[str] = []

        if solo_pasos:
            lineas.append(f"Paso a paso en **{info['titulo']}**:")
            lineas.append(info["como_usarlo"])
            vivos = self._resumen_vivo_modulo(clave, ctx, rol)
            if vivos:
                lineas.extend(vivos[:1])
            return "\n".join(lineas)

        if es_pantalla_actual:
            lineas.append(f"Estás en **{info['titulo']}**. {info['resumen']}")
        else:
            lineas.append(f"**{info['titulo']}**: {info['resumen']}")

        vivos = self._resumen_vivo_modulo(clave, ctx, rol)
        if vivos:
            lineas.extend(vivos)

        if info.get("subpestanas"):
            lineas.append("Sub-pestañas disponibles:")
            for idx, (sub_titulo, sub_desc) in enumerate(info["subpestanas"], start=1):
                lineas.append(f"{idx}. **{sub_titulo}**: {sub_desc}")
        else:
            lineas.append("Qué puedes hacer aquí:")
            for item in info.get("que_puedes_hacer") or []:
                lineas.append(f"- {item}")

        lineas.append(f"Cómo usarlo: {info['como_usarlo']}")
        return "\n".join(lineas)

    def _resolver_tema_para_preguntas(
        self,
        texto: str,
        texto_norm: str,
        dominio: List[Dict[str, Any]],
        historial: Optional[List[Dict[str, str]]],
    ) -> tuple[Optional[Dict[str, Any]], Optional[str]]:
        tema_kb = self._detectar_tema_en_texto(texto)
        tema_nombre = None
        if tema_kb is None and historial:
            for item in reversed(historial[-6:]):
                if item.get("rol") == "user" and _norm(item.get("mensaje", "")) == texto_norm:
                    continue
                encontrado = self._detectar_tema_en_texto(item.get("mensaje", ""))
                if encontrado:
                    tema_kb = encontrado
                    break
        if tema_kb is None and dominio:
            debil = dominio[0]
            tema_nombre = _etiqueta_tema_limpia(debil.get("tema"), debil.get("materia"))
            tema_kb = self._detectar_tema_en_texto(f"{debil.get('tema', '')} {debil.get('materia', '')}")
        return tema_kb, tema_nombre

    def _fallback_contextual(
        self,
        rol: str,
        seccion: str,
        ctx: Dict[str, Any],
        historial: Optional[List[Dict[str, str]]],
    ) -> str:
        clave = normalizar_seccion(seccion, rol)
        info = GUIA_PLATAFORMA.get(clave) or GUIA_PLATAFORMA["docente"]
        sugerencias_pantalla: Dict[str, List[str]] = {
            "cuestionarios": [
                "'¿Qué puedo hacer aquí?' (guía del Estudio de Cuestionarios con tus cuestionarios actuales)",
                "'Genera 3 preguntas sobre SQL' (reactivos A/B/C/D listos para copiar)",
            ],
            "historial": [
                "'¿Cómo funciona el historial?' (análisis post-partida, distractores y tus últimas partidas)",
                "'¿Qué temas debo reforzar?' (prioridades detectadas en los resultados)",
            ],
            "juego": [
                "'¿Cómo lanzo un juego en vivo?' (PIN, curso destino y guardado automático)",
                "'¿Qué cuestionarios tengo listos?'",
            ],
            "cursos": [
                "'¿Cómo creo un curso o cargo nómina Excel?' (código de 6 caracteres y cédula ecuatoriana)",
                "'¿Cómo van mis cursos?' (resumen de evaluados y promedio)",
            ],
            "carga": [
                "'¿Cómo importo notas desde Excel?' (plantilla por usuario o cédula)",
                "'¿Quién está en riesgo?' (alertas alimentadas por esas notas)",
            ],
            "admin": [
                "'¿Qué hay en Administración?' (Docentes, Períodos, IA, Moderación e Integraciones)",
                "'Estado de la IA y del prompt' o 'Alertas globales y períodos'",
            ],
            "docente": [
                "'¿Quién está en riesgo?' o '¿Qué temas reforzar y qué grupos armar?'",
                "'¿Qué hay en Cuestionarios?' o '¿Cómo funciona el historial?'",
            ],
        }
        sugs = sugerencias_pantalla.get(clave) or sugerencias_pantalla["docente"]
        extra_cross = (
            "'Resumen de la plataforma' o '¿Qué hay en Administración?'"
            if rol == "admin"
            else "'¿Cómo lanzo un juego en vivo?' o '¿Cómo importo notas?'"
        )

        # Evita repetir el mismo texto exacto si el último turno del asistente también fue fallback
        ultimo_bot = next(
            (m.get("mensaje", "") for m in reversed(historial or []) if m.get("rol") == "assistant"),
            "",
        )
        vivos = self._resumen_vivo_modulo(clave, ctx, rol)
        linea_viva = f" {vivos[0].lstrip('- ')}" if vivos else ""

        if "en la vista" in _norm(ultimo_bot):
            return (
                f"Dime con confianza qué necesitas hacer en **{info['titulo']}** o en cualquier otra pestaña "
                f"(Cuestionarios, Cursos, Juego en vivo, Historial, Importar notas"
                f"{', Administración' if rol == 'admin' else ''}).{linea_viva}\n"
                f"Por ejemplo, prueba: {sugs[0]}."
            )

        return (
            f"Te ayudo desde la vista **{info['titulo']}**.{linea_viva}\n"
            "Puedes pedirme directamente:\n"
            f"- {sugs[0]}\n"
            f"- {sugs[1]}\n"
            f"- O consultar otro módulo: {extra_cross}"
        )

    def _build_docente_prompt(
        self,
        mensaje: str,
        contexto_rol: Dict[str, Any],
        historial: Optional[List[Dict[str, str]]],
        contexto_texto: str = "",
    ) -> str:
        cursos = contexto_rol.get("cursos") or []
        curso_filtro = contexto_rol.get("curso_filtro")
        alertas = contexto_rol.get("alertas") or []
        dominio = contexto_rol.get("dominio_temas") or []
        grupos = contexto_rol.get("grupos_refuerzo") or []
        recs = contexto_rol.get("recomendaciones_docente") or []
        part = contexto_rol.get("participacion") or {}
        vel = contexto_rol.get("perfiles_velocidad") or {}
        cuest = contexto_rol.get("cuestionarios_resumen") or {}
        juegos = contexto_rol.get("juegos_resumen") or {}
        periodos_res = contexto_rol.get("periodos_resumen") or {}
        cursos_res = contexto_rol.get("cursos_resumen") or {}
        seccion = normalizar_seccion(contexto_rol.get("seccion_actual"), rol="docente")
        info_sec = GUIA_PLATAFORMA.get(seccion) or GUIA_PLATAFORMA["docente"]

        bloques: List[str] = [
            f"- Pantalla actual (`seccion_actual`): {info_sec['titulo']} (`{seccion}`) — {info_sec['resumen']}",
            f"- Resumen general: {contexto_texto or 'sin resumen'}",
        ]
        if periodos_res:
            bloques.append(
                f"- Períodos académicos: vigente={periodos_res.get('vigente') or 'sin vigente'} "
                f"(activos: {periodos_res.get('activos', 0)}, cerrados: {periodos_res.get('cerrados', 0)})"
            )
        if curso_filtro:
            etq = f"{curso_filtro.get('nombre', '')} {curso_filtro.get('paralelo') or ''}".strip()
            bloques.append(f"- Curso filtrado: {etq} (ID {curso_filtro.get('id')})")
        elif cursos:
            nombres = [
                f"{c['nombre']}{' ' + c['paralelo'] if c.get('paralelo') else ''} ({c.get('matriculados', 0)} est.)"
                for c in cursos[:6]
            ]
            bloques.append("- Cursos activos del docente: " + "; ".join(nombres))
        elif cursos_res:
            bloques.append(
                f"- Cursos: {cursos_res.get('activos', 0)} activos, {cursos_res.get('archivados', 0)} archivados"
            )

        if cuest:
            titulos_q = ", ".join(
                f"'{c['titulo']}' ({c.get('total_preguntas', 0)} preg.)"
                for c in (cuest.get("recientes") or [])[:4]
            )
            bloques.append(
                f"- Cuestionarios: {cuest.get('total', 0)} total ({cuest.get('propios', 0)} propios, "
                f"{cuest.get('ejemplos', 0)} ejemplos)" + (f" — {titulos_q}" if titulos_q else "")
            )
        if juegos:
            ult_j = ", ".join(
                f"PIN {j['pin']} '{j['titulo']}' ({j.get('participantes', 0)} part., {j.get('estado', '')})"
                for j in (juegos.get("recientes") or [])[:3]
            )
            bloques.append(
                f"- Juegos en vivo / Historial: {juegos.get('total', 0)} partidas "
                f"({juegos.get('terminados', 0)} terminadas, {juegos.get('en_curso', 0)} en curso)"
                + (f" — {ult_j}" if ult_j else "")
            )

        bloques.append(
            f"- Estudiantes: {contexto_rol.get('total_estudiantes', 0)} total, "
            f"{contexto_rol.get('estudiantes_evaluados', 0)} evaluados, "
            f"{contexto_rol.get('estudiantes_sin_intentos', 0)} sin intentos, "
            f"promedio {contexto_rol.get('promedio_curso', 0):g}/100"
        )
        if part:
            bloques.append(
                f"- Participación 7d: {part.get('activos_7d', 0)} activos, {part.get('inactivos_7d', 0)} inactivos"
            )
        if vel:
            bloques.append(
                f"- Perfiles de ritmo: {vel.get('impulsivos', 0)} impulsivos, "
                f"{vel.get('bloqueados', 0)} bloqueados, {vel.get('fluidos', 0)} fluidos"
            )

        if alertas:
            top_al = [
                f"{_nombre_estudiante_limpio(a)} (sev. {a.get('severidad')}, prom. {a.get('promedio', 0):g}/100, acción: {a.get('accion_sugerida', '')})"
                for a in alertas[:5]
            ]
            bloques.append("- Alertas prioritarias: " + " | ".join(top_al))
        if dominio:
            top_dom = [
                f"{_etiqueta_tema_limpia(t.get('tema'), t.get('materia'))} ({t['promedio']:g}/100, {t['estado']}, {t['estudiantes']} est.)"
                for t in dominio[:5]
            ]
            bloques.append("- Dominio de temas (más débiles primero): " + "; ".join(top_dom))
        if grupos:
            top_gr = [
                f"{_etiqueta_tema_limpia(g.get('tema'))} ({g['cantidad_estudiantes']} est.: {', '.join(_nombre_estudiante_limpio(e) for e in (g.get('estudiantes') or [])[:4])})"
                for g in grupos[:4]
            ]
            bloques.append("- Grupos de refuerzo sugeridos: " + " | ".join(top_gr))
        if recs:
            bloques.append("- Recomendaciones detectadas: " + " | ".join(recs[:4]))

        return (
            "Actúa como copiloto pedagógico y guía operativo del docente en esta plataforma educativa. "
            "Responde en español de forma natural, clara y accionable, basándote EXCLUSIVAMENTE en los datos reales "
            "y el mapa real de módulos proporcionados abajo. Si el docente pregunta por la pantalla actual o cualquier "
            "otro módulo de la plataforma, explícale con precisión qué hace e incluye sus cifras en vivo. "
            "Si pide preguntas de cuestionario, redacta reactivos de opción múltiple (A-D) indicando la respuesta correcta. "
            "Nunca inventes nombres, notas ni funciones inexistentes.\n\n"
            f"Mapa real de módulos de la plataforma (docente):\n{_mapa_plataforma_compacto('docente')}\n\n"
            "Datos en vivo del docente:\n"
            + "\n".join(bloques)
            + f"\n\nHistorial reciente:\n{self._formatear_historial(historial)}\n\n"
            + f"Consulta del docente: {mensaje}\n\n"
            + 'Responde SOLO en formato JSON válido con esta llave exacta:\n{"respuesta":"..."}'
        )

    def _generar_borrador_preguntas_tema(
        self,
        tema_kb: Optional[Dict[str, Any]],
        tema_nombre: Optional[str] = None,
    ) -> str:
        if tema_kb is not None and tema_kb["id"] in BANCO_PREGUNTAS_DOCENTE:
            nombre = tema_kb["nombre"]
            preguntas = BANCO_PREGUNTAS_DOCENTE[tema_kb["id"]]
            lineas = [f"Aquí tienes 3 borradores de preguntas de opción múltiple sobre **{nombre}** listos para tu cuestionario:\n"]
            letras = ("A", "B", "C", "D")
            for idx, q in enumerate(preguntas[:3], start=1):
                lineas.append(f"{idx}. {q['enunciado']}")
                for letra, opt in zip(letras, q["opciones"]):
                    lineas.append(f"   {letra}) {opt}")
                lineas.append(f"   Respuesta correcta: {q['correcta']}\n")
            lineas.append("Puedes copiarlas directamente al Estudio de Cuestionarios o pedirme otro tema.")
            return "\n".join(lineas)

        etiqueta = _etiqueta_tema_limpia(tema_nombre) if tema_nombre else "el tema seleccionado"
        return (
            f"Aquí tienes 3 borradores de preguntas estructuradas sobre **{etiqueta}** para adaptar a tu cuestionario:\n\n"
            f"1. ¿Cuál de las siguientes definiciones describe correctamente el concepto central de {etiqueta}?\n"
            f"   A) La definición formal y las condiciones bajo las cuales aplica {etiqueta}.\n"
            f"   B) Un caso aislado que contradice las reglas de {etiqueta}.\n"
            f"   C) Una característica secundaria sin relación con el objetivo de {etiqueta}.\n"
            f"   D) Una afirmación falsa o incompleta sobre {etiqueta}.\n"
            "   Respuesta correcta: A\n\n"
            f"2. Al aplicar {etiqueta} en un ejercicio práctico, ¿cuál es el paso correcto para evitar el error más frecuente?\n"
            f"   A) Omitir la verificación de condiciones iniciales.\n"
            f"   B) Verificar los supuestos, aplicar el procedimiento paso a paso y comprobar el resultado.\n"
            f"   C) Elegir el resultado por intuición sin validar los datos.\n"
            f"   D) Mezclar reglas de otro tema sin relación.\n"
            "   Respuesta correcta: B\n\n"
            f"3. Frente a un problema donde falla la solución esperada en {etiqueta}, ¿qué criterio permite diagnosticar la causa?\n"
            f"   A) Cambiar todos los datos sin revisar el planteamiento.\n"
            f"   B) Repetir el mismo procedimiento sin analizar el error.\n"
            f"   C) Identificar exactamente en qué paso se incumple una regla clave de {etiqueta} y corregirlo.\n"
            f"   D) Descartar la evidencia disponible.\n"
            "   Respuesta correcta: C\n\n"
            "Si quieres preguntas técnicas específicas, también tengo bancos listos para SQL JOIN, Normalización, Python, POO, Algoritmos, Redes, Seguridad, Ecuaciones, Funciones, Probabilidad, Lectura, Ortografía, Biología e Historia."
        )

    def _rule_based_docente_response(
        self,
        mensaje: str,
        contexto_rol: Optional[Dict[str, Any]],
        historial: Optional[List[Dict[str, str]]] = None,
    ) -> Dict[str, str]:
        texto = (mensaje or "").strip()
        ctx = contexto_rol or {}
        seccion_actual = normalizar_seccion(ctx.get("seccion_actual"), rol="docente")
        if not texto:
            return {
                "respuesta": self._fallback_contextual("docente", seccion_actual, ctx, historial),
                "fuente": "reglas",
            }

        texto_norm = _norm(texto)
        cursos = ctx.get("cursos") or []
        curso_filtro = ctx.get("curso_filtro")
        alertas = ctx.get("alertas") or []
        sin_actividad = ctx.get("estudiantes_sin_actividad") or []
        resumen_sev = ctx.get("resumen_severidad") or {}
        dominio = ctx.get("dominio_temas") or []
        grupos = ctx.get("grupos_refuerzo") or []
        recs = ctx.get("recomendaciones_docente") or []
        part = ctx.get("participacion") or {}
        vel = ctx.get("perfiles_velocidad") or {}
        total_est = int(ctx.get("total_estudiantes") or 0)
        evaluados = int(ctx.get("estudiantes_evaluados") or 0)
        sin_intentos = int(ctx.get("estudiantes_sin_intentos") or 0)
        promedio = float(ctx.get("promedio_curso") or 0.0)

        alcance_lbl = (
            f"el curso '{curso_filtro['nombre']}'"
            if curso_filtro
            else (f"tus {len(cursos)} curso(s) activo(s)" if cursos else "tus cursos")
        )
        de_alcance_lbl = (
            f"del curso '{curso_filtro['nombre']}'"
            if curso_filtro
            else f"de {alcance_lbl}"
        )

        # 0. Ayuda contextual sobre la pantalla actual ("¿qué puedo hacer aquí?")
        if self._es_consulta_pantalla_actual(texto_norm):
            return {
                "respuesta": self._responder_modulo_plataforma(
                    seccion_actual, ctx, rol="docente", es_pantalla_actual=True
                ),
                "fuente": "reglas",
            }

        # 1. Generador de preguntas para cuestionario (no secuestra preguntas sobre el módulo Cuestionarios)
        if self._es_peticion_generar_preguntas(texto_norm):
            tema_kb, tema_nombre = self._resolver_tema_para_preguntas(texto, texto_norm, dominio, historial)
            return {
                "respuesta": self._generar_borrador_preguntas_tema(tema_kb, tema_nombre=tema_nombre),
                "fuente": "reglas",
            }

        # 2. Consultas sobre cualquier módulo/pestaña de la plataforma (funciona desde cualquier pantalla)
        modulo_ped = self._detectar_modulo_plataforma(texto_norm, rol="docente")
        if modulo_ped is not None:
            return {
                "respuesta": self._responder_modulo_plataforma(modulo_ped, ctx, rol="docente"),
                "fuente": "reglas",
            }

        # 2b. Seguimiento multi-turno sobre el último módulo explicado ("¿cómo creo uno?", "paso a paso")
        if self._es_seguimiento_modulo(texto_norm):
            mod_hist = self._detectar_modulo_en_historial(historial, texto, rol="docente")
            modulo_destino = mod_hist or normalizar_seccion(seccion_actual, rol="docente")
            return {
                "respuesta": self._responder_modulo_plataforma(
                    modulo_destino, ctx, rol="docente", solo_pasos=True
                ),
                "fuente": "reglas",
            }

        # 3. Estudiantes en riesgo y alertas prioritarias
        if any(
            k in texto_norm
            for k in (
                "riesgo", "alerta", "quien necesita ayuda", "reprob", "bajo rendimiento",
                "prioridad", "atencion", "peligro", "critico", "peor nota", "mas bajos",
            )
        ):
            if not alertas:
                extra_sin = (
                    f" Eso sí, tienes {len(sin_actividad)} estudiante(s) sin intentos registrados aún; conviene invitarlos a su primera práctica."
                    if sin_actividad
                    else ""
                )
                return {
                    "respuesta": (
                        f"En {alcance_lbl} no hay alertas activas de riesgo académico en este momento "
                        f"(evaluados: {evaluados}/{total_est}, promedio: {promedio:g}/100).{extra_sin}"
                    ),
                    "fuente": "reglas",
                }
            alta = int(resumen_sev.get("alta") or 0)
            media = int(resumen_sev.get("media") or 0)
            baja = int(resumen_sev.get("baja") or 0)
            lineas = [
                f"En {alcance_lbl} hay {len(alertas)} estudiante(s) con alerta (alta: {alta}, media: {media}, baja: {baja}):"
            ]
            for idx, a in enumerate(alertas[:5], start=1):
                nombre = _nombre_estudiante_limpio(a)
                sev = str(a.get("severidad", "media")).upper()
                prom_est = a.get("promedio", 0)
                accion = a.get("accion_sugerida") or "Revisar intentos recientes y dar seguimiento personalizado."
                lineas.append(f"{idx}. {nombre} [{sev}] — promedio {prom_est:g}/100. Acción sugerida: {accion}")
            if sin_actividad:
                lineas.append(f"Adicionalmente, {len(sin_actividad)} estudiante(s) aún no registran intentos.")
            return {"respuesta": "\n".join(lineas), "fuente": "reglas"}

        # 4. Estrategias pedagógicas, participación y ritmo
        if any(
            k in texto_norm
            for k in (
                "estrategia", "impulsiv", "bloquead", "motivac", "motivar",
                "participac", "inactiv", "ritmo", "velocidad", "dinamica", "como mejorar",
            )
        ):
            impulsivos = int(vel.get("impulsivos") or 0)
            bloqueados = int(vel.get("bloqueados") or 0)
            activos_7d = int(part.get("activos_7d") or 0)
            inactivos_7d = int(part.get("inactivos_7d") or 0)

            lineas = [
                f"Estrategias pedagógicas basadas en los datos actuales {de_alcance_lbl} "
                f"(activos últimos 7 días: {activos_7d}, inactivos 7d: {inactivos_7d}, sin intentos: {sin_intentos}):"
            ]
            if impulsivos > 0:
                lineas.append(
                    f"- Ritmo impulsivo ({impulsivos} est.): aplica pausa guiada de 15 segundos antes de responder y pide justificar por qué descartan dos opciones."
                )
            if bloqueados > 0:
                lineas.append(
                    f"- Bloqueo con tiempo alto ({bloqueados} est.): trabaja 2 ejemplos resueltos paso a paso (andamiaje) antes de pasar a preguntas cronometradas."
                )
            if inactivos_7d > 0 or sin_intentos > 0:
                lineas.append(
                    f"- Reactivación de participación ({inactivos_7d + sin_intentos} est. rezagados): abre la clase con una partida en vivo corta de 5 preguntas diagnósticas para activar a todo el grupo."
                )
            if dominio and dominio[0]["promedio"] < 75:
                peor_etq = _etiqueta_tema_limpia(dominio[0].get("tema"), dominio[0].get("materia"))
                lineas.append(
                    f"- Práctica espaciada en '{peor_etq}' ({dominio[0]['promedio']:g}/100): combina 10 min de repaso visual + mini-quiz de salida de 3 reactivos."
                )
            if len(lineas) == 1:
                lineas.append(
                    "- Mantén prácticas cortas de recuperación activa (3-5 preguntas al cierre de clase) y desafíos progresivos para sostener la racha y motivación."
                )
            return {"respuesta": "\n".join(lineas), "fuente": "reglas"}

        # 5. Temas débiles, grupos de refuerzo y plan de clase
        if re.search(r"\bplan\b", texto_norm) or any(
            k in texto_norm
            for k in (
                "que reforzar", "temas debiles", "tema debil", "refuerzo", "reforzar", "grupos",
                "plan de clase", "proxima clase", "sesion", "repasar", "dominio", "que ensenar", "temas",
            )
        ):
            lineas = []
            if dominio:
                debiles = [t for t in dominio if t.get("estado") == "reforzar"] or dominio[:3]
                resumen_temas = "; ".join(
                    f"{_etiqueta_tema_limpia(t.get('tema'), t.get('materia'))} ({t['promedio']:g}/100, {t['estudiantes']} est.)"
                    for t in debiles[:4]
                )
                lineas.append(f"Temas prioritarios para reforzar en {alcance_lbl}: {resumen_temas}.")
            else:
                lineas.append(f"Todavía no hay suficientes intentos por tema en {alcance_lbl} para armar un mapa de dominio.")

            if grupos:
                lineas.append("Grupos de refuerzo recomendados:")
                for g in grupos[:3]:
                    nombres_est = ", ".join(
                        _nombre_estudiante_limpio(e)
                        for e in (g.get("estudiantes") or [])[:5]
                    )
                    lineas.append(
                        f"- {_etiqueta_tema_limpia(g.get('tema'))} ({g['cantidad_estudiantes']} est., prom. {g['promedio']:g}/100): {nombres_est}"
                    )

            if recs:
                lineas.append("Acciones sugeridas para la próxima clase:")
                for r in recs[:3]:
                    lineas.append(f"- {r}")

            if dominio:
                peor_etq = _etiqueta_tema_limpia(dominio[0].get("tema"), dominio[0].get("materia"))
                lineas.append(f"Si quieres, pídeme 'genera preguntas de {peor_etq}' para armar una práctica de refuerzo.")
            return {"respuesta": "\n".join(lineas), "fuente": "reglas"}

        # 6. Saludo o resumen general
        es_saludo = bool(
            re.match(r"^(hola|buenas|buenos dias|buenas tardes|buenas noches|hey|saludos)\b", texto_norm)
        )
        if es_saludo or any(
            k in texto_norm
            for k in ("resumen", "como van", "estado", "panorama", "diagnostico", "estadisticas", "cursos")
        ):
            saludo = "¡Hola! " if es_saludo else ""
            alta = int(resumen_sev.get("alta") or 0)
            media = int(resumen_sev.get("media") or 0)
            partes = [
                f"{saludo}Resumen actual {de_alcance_lbl}: "
                f"{evaluados} de {total_est} estudiante(s) evaluados, promedio general de {promedio:g}/100."
            ]
            if alertas:
                partes.append(f"Alertas activas: {len(alertas)} (alta: {alta}, media: {media}).")
            else:
                partes.append("Alertas activas: 0 estudiantes en riesgo detectados.")
            if dominio:
                peor = dominio[0]
                peor_etq = _etiqueta_tema_limpia(peor.get("tema"), peor.get("materia"))
                partes.append(
                    f"Tema #1 a reforzar: '{peor_etq}' ({peor['promedio']:g}/100 en {peor['estudiantes']} est.)."
                )
            elif recs:
                partes.append(f"Siguiente paso sugerido: {recs[0]}")
            cuest_res = ctx.get("cuestionarios_resumen") or {}
            juegos_res = ctx.get("juegos_resumen") or {}
            if cuest_res or juegos_res:
                partes.append(
                    f"Recursos: {int(cuest_res.get('total') or 0)} cuestionario(s) y {int(juegos_res.get('total') or 0)} partida(s) en historial."
                )
            partes.append(
                "Pregúntame '¿Quién está en riesgo?', '¿Qué temas reforzar?', "
                "'Genera preguntas para cuestionario' o sobre cualquier pestaña (Cursos, Cuestionarios, Juego en vivo, Historial, Importar notas)."
            )
            return {"respuesta": " ".join(partes), "fuente": "reglas"}

        # 7. Tema específico mencionado por el docente
        tema_mencionado = self._detectar_tema_en_texto(texto)
        if tema_mencionado is not None:
            metrica = next(
                (
                    t for t in dominio
                    if self._detectar_tema_en_texto(f"{t.get('tema', '')} {t.get('materia', '')}") is tema_mencionado
                ),
                None,
            )
            info_curso = (
                f"En tus registros actuales, '{_etiqueta_tema_limpia(metrica.get('tema'), metrica.get('materia'))}' "
                f"tiene un promedio de {metrica['promedio']:g}/100 ({metrica['estudiantes']} est., estado: {metrica['estado']}). "
                if metrica
                else ""
            )
            return {
                "respuesta": (
                    f"{info_curso}Sobre **{tema_mencionado['nombre']}**, el error más común a vigilar en clase es: "
                    f"{tema_mencionado['errores_comunes']} "
                    f"Pídeme 'genera preguntas de {tema_mencionado['nombre']}' si quieres 3 reactivos listos para evaluar."
                ),
                "fuente": "reglas",
            }

        # 8. Fallback inteligente contextualizado a la pantalla actual (no repetitivo)
        return {
            "respuesta": self._fallback_contextual("docente", seccion_actual, ctx, historial),
            "fuente": "reglas",
        }

    def _build_admin_prompt(
        self,
        mensaje: str,
        contexto_rol: Dict[str, Any],
        historial: Optional[List[Dict[str, str]]],
        contexto_texto: str = "",
    ) -> str:
        periodo = contexto_rol.get("periodo_vigente")
        periodos_res = contexto_rol.get("periodos_resumen") or {}
        periodo_txt = (
            periodo.get("nombre")
            if isinstance(periodo, dict)
            else (periodos_res.get("vigente") or "sin período vigente")
        )
        alertas = contexto_rol.get("alertas_globales") or {}
        debiles = contexto_rol.get("dominio_temas") or contexto_rol.get("temas_debiles_globales") or []
        grupos = contexto_rol.get("grupos_refuerzo") or []
        cuest = contexto_rol.get("cuestionarios_resumen") or {}
        juegos = contexto_rol.get("juegos_resumen") or {}
        cursos_res = contexto_rol.get("cursos_resumen") or {}
        integ_res = contexto_rol.get("integraciones_resumen") or {}
        ia = contexto_rol.get("ia_status") or self.get_status()
        prompt_preview = (ia.get("ai_system_prompt_efectivo") or "")[:180]
        seccion = normalizar_seccion(contexto_rol.get("seccion_actual"), rol="admin")
        info_sec = GUIA_PLATAFORMA.get(seccion) or GUIA_PLATAFORMA["admin"]

        bloques = [
            f"- Pantalla actual (`seccion_actual`): {info_sec['titulo']} (`{seccion}`) — {info_sec['resumen']}",
            f"- Resumen institucional: {contexto_texto or 'sin resumen'}",
            f"- Período vigente: {periodo_txt} (activos: {periodos_res.get('activos', contexto_rol.get('periodos_activos', 0))}, cerrados: {periodos_res.get('cerrados', contexto_rol.get('periodos_cerrados', 0))})",
            f"- Cursos: {cursos_res.get('activos', contexto_rol.get('cursos_activos', 0))} activos de {cursos_res.get('total', contexto_rol.get('cursos_totales', 0))} totales",
            f"- Usuarios: {contexto_rol.get('docentes_activos', 0)}/{contexto_rol.get('total_docentes', 0)} docentes activos, "
            f"{contexto_rol.get('total_estudiantes', 0)} estudiantes, {contexto_rol.get('total_intentos', 0)} intentos totales, "
            f"promedio global {contexto_rol.get('promedio_global', 0):g}/100",
            f"- Alertas globales: {alertas.get('total_alertas', 0)} (alta: {alertas.get('alta', 0)}, media: {alertas.get('media', 0)}, sin actividad: {alertas.get('sin_actividad', 0)})",
            f"- Cuestionarios: {cuest.get('total', 0)} total ({cuest.get('propios', 0)} creados, {cuest.get('ejemplos', 0)} de ejemplo)",
            f"- Juegos en vivo / Historial: {juegos.get('total', 0)} partidas ({juegos.get('terminados', 0)} terminadas, {juegos.get('en_curso', 0)} en curso)",
            f"- Integraciones: habilitadas={', '.join(integ_res.get('habilitadas') or []) or 'ninguna'}, tokens activos={integ_res.get('tokens_activos', 0)}, palabras prohibidas={contexto_rol.get('palabras_prohibidas', integ_res.get('palabras_prohibidas', 0))}",
            f"- Motor IA: modo={ia.get('modo_actual')}, ai_enabled={ia.get('ai_enabled')}, provider={ia.get('provider')}, model={ia.get('model')}, provider_ready={ia.get('provider_ready')}",
            f"- Prompt base del sistema: {'personalizado activo' if ia.get('ai_system_prompt_custom_activo') else 'predeterminado'} — extracto: \"{prompt_preview}\"",
        ]
        if cuest.get("recientes"):
            bloques.append(
                "- Cuestionarios recientes: "
                + "; ".join(f"'{c['titulo']}' ({c.get('total_preguntas', 0)} preg.)" for c in cuest["recientes"][:4])
            )
        if juegos.get("recientes"):
            bloques.append(
                "- Partidas recientes: "
                + "; ".join(
                    f"PIN {j['pin']} '{j['titulo']}' ({j.get('participantes', 0)} part., {j.get('estado', '')})"
                    for j in juegos["recientes"][:3]
                )
            )
        if debiles:
            bloques.append(
                "- Temas más débiles a nivel global: "
                + "; ".join(
                    f"{_etiqueta_tema_limpia(t.get('tema'), t.get('materia'))} ({t['promedio']:g}/100, {t['estudiantes']} est.)"
                    for t in debiles[:4]
                )
            )
        if grupos:
            bloques.append(
                "- Grupos de refuerzo globales: "
                + " | ".join(
                    f"{_etiqueta_tema_limpia(g.get('tema'))} ({g['cantidad_estudiantes']} est.)"
                    for g in grupos[:4]
                )
            )

        return (
            "Actúa como copiloto operativo y pedagógico integral para el administrador de esta plataforma educativa "
            "(el administrador tiene acceso tanto a todas las funciones docentes como a la gestión institucional). "
            "Responde en español de forma clara, natural y accionable basándote EXCLUSIVAMENTE en los datos reales "
            "y el mapa real de módulos indicados abajo. Si pregunta por la pantalla actual o cualquier otro módulo, "
            "explícalo con precisión incluyendo cifras en vivo y pasos concretos. Si pide generar preguntas de cuestionario, "
            "redacta reactivos claros de opción múltiple (A-D) marcando la respuesta correcta. No inventes cifras ni módulos.\n\n"
            f"Mapa real de módulos de la plataforma (admin):\n{_mapa_plataforma_compacto('admin')}\n\n"
            "Snapshot en vivo de la plataforma:\n"
            + "\n".join(bloques)
            + f"\n\nHistorial reciente:\n{self._formatear_historial(historial)}\n\n"
            + f"Consulta del administrador: {mensaje}\n\n"
            + 'Responde SOLO en formato JSON válido con esta llave exacta:\n{"respuesta":"..."}'
        )

    def _rule_based_admin_response(
        self,
        mensaje: str,
        contexto_rol: Optional[Dict[str, Any]],
        historial: Optional[List[Dict[str, str]]] = None,
    ) -> Dict[str, str]:
        texto = (mensaje or "").strip()
        ctx = contexto_rol or {}
        seccion_actual = normalizar_seccion(ctx.get("seccion_actual"), rol="admin")
        if not texto:
            return {
                "respuesta": self._fallback_contextual("admin", seccion_actual, ctx, historial),
                "fuente": "reglas",
            }

        texto_norm = _norm(texto)
        periodo = ctx.get("periodo_vigente")
        periodos_res = ctx.get("periodos_resumen") or {}
        periodo_nombre = (
            periodo.get("nombre")
            if isinstance(periodo, dict)
            else (periodos_res.get("vigente") or "Sin período vigente")
        )
        periodos_activos = int(periodos_res.get("activos") if periodos_res else (ctx.get("periodos_activos") or 0))
        periodos_cerrados = int(periodos_res.get("cerrados") if periodos_res else (ctx.get("periodos_cerrados") or 0))
        cursos_res = ctx.get("cursos_resumen") or {}
        cursos_activos = int(cursos_res.get("activos") if cursos_res else (ctx.get("cursos_activos") or 0))
        cursos_totales = int(cursos_res.get("total") if cursos_res else (ctx.get("cursos_totales") or 0))
        docentes_activos = int(ctx.get("docentes_activos") or 0)
        total_docentes = int(ctx.get("total_docentes") or 0)
        total_estudiantes = int(ctx.get("total_estudiantes") or 0)
        total_intentos = int(ctx.get("total_intentos") or 0)
        promedio_global = float(ctx.get("promedio_global") or 0.0)
        alertas = ctx.get("alertas_globales") or {}
        debiles = ctx.get("dominio_temas") or ctx.get("temas_debiles_globales") or []
        grupos = ctx.get("grupos_refuerzo") or []
        part = ctx.get("participacion") or {}
        vel = ctx.get("perfiles_velocidad") or {}
        cuest_res = ctx.get("cuestionarios_resumen") or {}
        juegos_res = ctx.get("juegos_resumen") or {}
        ia = ctx.get("ia_status") or self.get_status()

        # 0. Ayuda contextual sobre la pantalla actual ("¿qué puedo hacer aquí?")
        if self._es_consulta_pantalla_actual(texto_norm):
            return {
                "respuesta": self._responder_modulo_plataforma(
                    seccion_actual, ctx, rol="admin", es_pantalla_actual=True
                ),
                "fuente": "reglas",
            }

        # 1. Generador de preguntas para cuestionario (capacidad docente también disponible para admin)
        if self._es_peticion_generar_preguntas(texto_norm):
            tema_kb, tema_nombre = self._resolver_tema_para_preguntas(texto, texto_norm, debiles, historial)
            return {
                "respuesta": self._generar_borrador_preguntas_tema(tema_kb, tema_nombre=tema_nombre),
                "fuente": "reglas",
            }

        # 2. Estado de IA y configuración de System Prompt (incluye cómo cambiarlo)
        if re.search(r"\b(ia|llm)\b", texto_norm) or any(
            k in texto_norm
            for k in (
                "prompt", "modelo", "proveedor", "config", "prueba", "probar",
                "openai", "gemini", "anthropic", "ollama",
            )
        ):
            custom_activo = bool(ia.get("ai_system_prompt_custom_activo"))
            estado_prompt = "Personalizado activo" if custom_activo else "Predeterminado del sistema"
            prompt_efectivo = (ia.get("ai_system_prompt_efectivo") or DEFAULT_SYSTEM_PROMPT).strip()
            extracto = prompt_efectivo[:140] + ("..." if len(prompt_efectivo) > 140 else "")
            modo = ia.get("modo_actual", "reglas")
            nota_modo = (
                "Con modo 'ia' activo, cada consulta de feedback y chat envía este prompt como instrucción de sistema."
                if modo == "ia"
                else "Actualmente el motor opera en modo 'reglas' (sin llamadas al LLM). Habilita IA y configura una credencial/proveedor listo para ver el prompt reflejado en respuestas del LLM."
            )
            return {
                "respuesta": (
                    f"Estado actual del motor IA:\n"
                    f"- Modo operativo: {modo} (IA habilitada: {'sí' if ia.get('ai_enabled') else 'no'}, "
                    f"proveedor listo: {'sí' if ia.get('provider_ready') else 'no'})\n"
                    f"- Proveedor y modelo: {ia.get('provider')} / {ia.get('model')}\n"
                    f"- Prompt base del sistema: {estado_prompt}\n"
                    f"- Extracto efectivo: \"{extracto}\"\n"
                    "- Cómo editarlo: ve a Administración > Inteligencia artificial, elige un preset o personaliza el Prompt base y guarda (dejarlo vacío restaura el predeterminado).\n"
                    f"{nota_modo} En las respuestas de feedback y chat se añade automáticamente una regla interna de formato JSON para evitar errores de parseo."
                ),
                "fuente": "reglas",
            }

        # 3. Consultas sobre cualquier módulo/pestaña de la plataforma (cross-tab)
        modulo_ped = self._detectar_modulo_plataforma(texto_norm, rol="admin")
        if modulo_ped is not None:
            return {
                "respuesta": self._responder_modulo_plataforma(modulo_ped, ctx, rol="admin"),
                "fuente": "reglas",
            }

        # 3b. Seguimiento multi-turno sobre el último módulo explicado ("¿cómo creo uno?", "paso a paso")
        if self._es_seguimiento_modulo(texto_norm):
            mod_hist = self._detectar_modulo_en_historial(historial, texto, rol="admin")
            modulo_destino = mod_hist or normalizar_seccion(seccion_actual, rol="admin")
            return {
                "respuesta": self._responder_modulo_plataforma(
                    modulo_destino, ctx, rol="admin", solo_pasos=True
                ),
                "fuente": "reglas",
            }

        # 4. Grupos de refuerzo y estrategias pedagógicas (cross-capability docente para admin)
        if any(
            k in texto_norm
            for k in (
                "grupos de refuerzo", "grupo de refuerzo", "que reforzar", "refuerzo",
                "reforzar", "temas debiles", "tema debil", "que temas", "plan de clase",
            )
        ):
            lineas: List[str] = []
            if debiles:
                resumen_t = "; ".join(
                    f"{_etiqueta_tema_limpia(t.get('tema'), t.get('materia'))} ({t['promedio']:g}/100, {t['estudiantes']} est.)"
                    for t in debiles[:4]
                )
                lineas.append(f"Temas prioritarios para reforzar a nivel global: {resumen_t}.")
            else:
                lineas.append("Todavía no hay suficientes intentos por tema para armar el mapa global de dominio.")
            if grupos:
                lineas.append("Grupos de refuerzo recomendados:")
                for g in grupos[:3]:
                    nombres_est = ", ".join(
                        _nombre_estudiante_limpio(e) for e in (g.get("estudiantes") or [])[:5]
                    )
                    lineas.append(
                        f"- {_etiqueta_tema_limpia(g.get('tema'))} ({g['cantidad_estudiantes']} est., prom. {g['promedio']:g}/100): {nombres_est}"
                    )
            if debiles:
                peor_etq = _etiqueta_tema_limpia(debiles[0].get("tema"), debiles[0].get("materia"))
                lineas.append(f"Si quieres, pídeme 'genera 3 preguntas de {peor_etq}' para crear un cuestionario de refuerzo.")
            return {"respuesta": "\n".join(lineas), "fuente": "reglas"}

        if any(
            k in texto_norm
            for k in ("estrategia", "impulsiv", "bloquead", "motivac", "motivar", "participac", "ritmo")
        ):
            impulsivos = int(vel.get("impulsivos") or 0)
            bloqueados = int(vel.get("bloqueados") or 0)
            activos_7d = int(part.get("activos_7d") or 0)
            inactivos_7d = int(part.get("inactivos_7d") or 0)
            sin_intentos = int(ctx.get("estudiantes_sin_intentos") or alertas.get("sin_actividad") or 0)
            lineas = [
                f"Estrategias pedagógicas sugeridas según los datos globales "
                f"(activos 7d: {activos_7d}, inactivos 7d: {inactivos_7d}, sin intentos: {sin_intentos}):"
            ]
            if impulsivos > 0:
                lineas.append(
                    f"- Ritmo impulsivo ({impulsivos} est.): aplicar pausa guiada de 15 segundos antes de responder y justificar opciones descartadas."
                )
            if bloqueados > 0:
                lineas.append(
                    f"- Bloqueo con tiempo alto ({bloqueados} est.): iniciar con ejemplos resueltos paso a paso antes de partidas cronometradas."
                )
            if inactivos_7d > 0 or sin_intentos > 0:
                lineas.append(
                    f"- Reactivación ({inactivos_7d + sin_intentos} est. rezagados): lanzar una partida diagnóstica breve de 5 preguntas en Juego en vivo."
                )
            if len(lineas) == 1:
                lineas.append("- Mantener mini-partidas de recuperación activa al cierre de clase y seguimiento semanal en Panel docente.")
            return {"respuesta": "\n".join(lineas), "fuente": "reglas"}

        # 5. Alertas globales, salud académica, cursos y períodos
        if any(
            k in texto_norm
            for k in ("alerta", "riesgo", "salud", "curso", "periodo", "temas debiles", "rendimiento")
        ):
            total_al = int(alertas.get("total_alertas") or 0)
            alta = int(alertas.get("alta") or 0)
            media = int(alertas.get("media") or 0)
            baja = int(alertas.get("baja") or 0)
            sin_act = int(alertas.get("sin_actividad") or 0)
            lineas = [
                f"Salud académica e infraestructura actual:\n"
                f"- Período vigente: {periodo_nombre} (activos: {periodos_activos}, cerrados: {periodos_cerrados})\n"
                f"- Cursos: {cursos_activos} activos de {cursos_totales} totales\n"
                f"- Alertas globales: {total_al} (alta: {alta}, media: {media}, baja: {baja}) y {sin_act} estudiante(s) sin actividad."
            ]
            top_riesgo = alertas.get("top_riesgo") or []
            if top_riesgo:
                casos = "; ".join(
                    f"{_nombre_estudiante_limpio(c)} ({str(c['severidad']).upper()}, {c['promedio']:g}/100)"
                    for c in top_riesgo[:3]
                )
                lineas.append(f"- Casos prioritarios: {casos}.")
            if debiles:
                temas_txt = "; ".join(
                    f"{_etiqueta_tema_limpia(t.get('tema'), t.get('materia'))} ({t['promedio']:g}/100, {t['estudiantes']} est.)"
                    for t in debiles[:4]
                )
                lineas.append(f"- Temas más débiles globalmente: {temas_txt}.")
            else:
                lineas.append("- Aún no hay temas débiles agregados suficientes en los cursos activos.")
            return {"respuesta": "\n".join(lineas), "fuente": "reglas"}

        # 6. Preguntas directas de conteo ("¿cuántos estudiantes hay?", "¿cuántos docentes?")
        if re.search(r"\bcuant[oa]s?\b", texto_norm):
            return {
                "respuesta": (
                    f"Conteos actuales en la plataforma: {total_estudiantes} estudiante(s), "
                    f"{docentes_activos}/{total_docentes} docente(s) activos, "
                    f"{cursos_activos}/{cursos_totales} curso(s) activos, "
                    f"{int(cuest_res.get('total') or 0)} cuestionario(s), "
                    f"{int(juegos_res.get('total') or 0)} partida(s) registradas y "
                    f"{total_intentos} intento(s) evaluados (promedio global: {promedio_global:g}/100)."
                ),
                "fuente": "reglas",
            }

        # 7. Saludo o resumen institucional general
        es_saludo = bool(
            re.match(r"^(hola|buenas|buenos dias|buenas tardes|buenas noches|hey|saludos)\b", texto_norm)
        )
        if es_saludo or any(
            k in texto_norm
            for k in ("resumen", "estado", "estadisticas", "plataforma", "panorama", "metricas", "dashboard", "diagnostico", "como esta")
        ):
            saludo = "¡Hola! " if es_saludo else ""
            prompt_lbl = "personalizado" if ia.get("ai_system_prompt_custom_activo") else "predeterminado"
            return {
                "respuesta": (
                    f"{saludo}Resumen global de la plataforma:\n"
                    f"- Período vigente: {periodo_nombre}\n"
                    f"- Cursos activos: {cursos_activos} (de {cursos_totales} totales)\n"
                    f"- Docentes activos: {docentes_activos}/{total_docentes} | Estudiantes: {total_estudiantes}\n"
                    f"- Cuestionarios: {int(cuest_res.get('total') or 0)} | Partidas en historial: {int(juegos_res.get('total') or 0)}\n"
                    f"- Intentos registrados: {total_intentos} (promedio global: {promedio_global:g}/100)\n"
                    f"- Alertas globales: {alertas.get('total_alertas', 0)} (alta: {alertas.get('alta', 0)}, media: {alertas.get('media', 0)})\n"
                    f"- Motor IA: modo {ia.get('modo_actual', 'reglas')} ({ia.get('provider')} / {ia.get('model')}), prompt {prompt_lbl}."
                ),
                "fuente": "reglas",
            }

        # 8. Tema académico específico consultado por el admin
        tema_mencionado = self._detectar_tema_en_texto(texto)
        if tema_mencionado is not None:
            metrica = next(
                (
                    t for t in debiles
                    if self._detectar_tema_en_texto(f"{t.get('tema', '')} {t.get('materia', '')}") is tema_mencionado
                ),
                None,
            )
            info_global = (
                f"A nivel global, '{_etiqueta_tema_limpia(metrica.get('tema'), metrica.get('materia'))}' "
                f"registra un promedio de {metrica['promedio']:g}/100 ({metrica['estudiantes']} est., estado: {metrica['estado']}). "
                if metrica
                else ""
            )
            return {
                "respuesta": (
                    f"{info_global}Sobre **{tema_mencionado['nombre']}**, el error más común a vigilar es: "
                    f"{tema_mencionado['errores_comunes']} "
                    f"Pídeme 'genera 3 preguntas de {tema_mencionado['nombre']}' si quieres reactivos listos para Cuestionarios."
                ),
                "fuente": "reglas",
            }

        # 9. Fallback inteligente contextualizado a la pantalla actual (no repetitivo)
        return {
            "respuesta": self._fallback_contextual("admin", seccion_actual, ctx, historial),
            "fuente": "reglas",
        }

    def generate_assistant_response(
        self,
        mensaje: str,
        rol: str,
        contexto_rol: Optional[Dict[str, Any]] = None,
        historial: Optional[List[Dict[str, str]]] = None,
        contexto_texto: str = "",
    ) -> Dict[str, str]:
        """Despachador unificado del asistente multi-rol (estudiante, docente, admin)."""
        rol_norm = (rol or "estudiante").strip().lower()
        if rol_norm == "estudiante":
            return self.generar_respuesta_chat(
                mensaje_usuario=mensaje,
                historial=historial,
                contexto_estudiante=contexto_texto or None,
                perfil_estudiante=contexto_rol,
            )

        ctx = contexto_rol or {}
        if rol_norm == "docente":
            if self.ai_enabled and self.is_provider_ready():
                prompt = self._build_docente_prompt(mensaje, ctx, historial, contexto_texto)
                ai_data = self._call_chat_provider(prompt)
                if ai_data and "respuesta" in ai_data:
                    return {"respuesta": ai_data["respuesta"], "fuente": "ia"}
            return self._rule_based_docente_response(mensaje, ctx, historial)

        if rol_norm == "admin":
            if self.ai_enabled and self.is_provider_ready():
                prompt = self._build_admin_prompt(mensaje, ctx, historial, contexto_texto)
                ai_data = self._call_chat_provider(prompt)
                if ai_data and "respuesta" in ai_data:
                    return {"respuesta": ai_data["respuesta"], "fuente": "ia"}
            return self._rule_based_admin_response(mensaje, ctx, historial)

        return self._rule_based_chat_response(
            mensaje, historial, contexto_texto or None, perfil_estudiante=ctx
        )

    def generar_feedback(
        self,
        puntaje: float,
        tendencia: str,
        nivel: str,
        errores_frecuentes: Optional[List[str]],
        tema: Optional[str],
        mensaje_base: str,
        recomendacion_base: str,
        materia: Optional[str] = None,
        tiempo_respuesta: Optional[float] = None,
        promedio_historico: Optional[float] = None,
        diagnostico: Optional[Dict] = None,
    ) -> Dict[str, str]:
        """
        Retorna feedback IA si esta habilitada y disponible; si no, retorna feedback base.
        """
        fallback = {
            "mensaje": mensaje_base,
            "recomendacion": recomendacion_base,
            "fuente": "reglas",
        }

        if not self.ai_enabled:
            return fallback

        prompt = self._build_prompt(
            puntaje=puntaje,
            tendencia=tendencia,
            nivel=nivel,
            errores_frecuentes=errores_frecuentes,
            tema=tema,
            mensaje_base=mensaje_base,
            recomendacion_base=recomendacion_base,
            materia=materia,
            tiempo_respuesta=tiempo_respuesta,
            promedio_historico=promedio_historico,
            diagnostico=diagnostico,
        )

        if self.provider == "openai":
            ai_data = self._generate_openai(prompt)
        elif self.provider == "openai_compatible":
            ai_data = self._generate_openai_compatible(prompt)
        elif self.provider == "anthropic":
            ai_data = self._generate_anthropic(prompt)
        elif self.provider == "gemini":
            ai_data = self._generate_gemini(prompt)
        elif self.provider == "local_ollama":
            ai_data = self._generate_ollama(prompt)
        else:
            self._log_failure("unsupported_provider")
            ai_data = None

        if not ai_data:
            return fallback

        return {
            "mensaje": ai_data["mensaje"],
            "recomendacion": ai_data["recomendacion"],
            "fuente": "ia",
        }

    def generar_respuesta_chat(
        self,
        mensaje_usuario: str,
        historial: Optional[List[Dict[str, str]]],
        contexto_estudiante: Optional[str],
        perfil_estudiante: Optional[Dict] = None,
    ) -> Dict[str, str]:
        """Genera una respuesta conversacional usando memoria reciente y diagnóstico."""
        if not self.ai_enabled:
            return self._rule_based_chat_response(
                mensaje_usuario, historial, contexto_estudiante, perfil_estudiante=perfil_estudiante
            )

        prompt = self._build_chat_prompt(
            mensaje_usuario,
            historial,
            contexto_estudiante,
            perfil_estudiante=perfil_estudiante,
        )

        ai_data = self._call_chat_provider(prompt)

        if not ai_data:
            return self._rule_based_chat_response(
                mensaje_usuario, historial, contexto_estudiante, perfil_estudiante=perfil_estudiante
            )

        if "respuesta" in ai_data:
            return {"respuesta": ai_data["respuesta"], "fuente": "ia"}

        return self._rule_based_chat_response(
            mensaje_usuario, historial, contexto_estudiante, perfil_estudiante=perfil_estudiante
        )


def get_ai_engine(db: Optional[Session] = None) -> AIFeedbackEngine:
    return AIFeedbackEngine(db)

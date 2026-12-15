"""
Script reproducible para reiniciar `students.db` desde cero con datos educativos
realistas (contexto escolar ecuatoriano) y generar 4 archivos de prueba listos
para subir en `datos_prueba/`.

Uso:
    .\\venv\\Scripts\\python.exe generar_datos_prueba.py
"""
from __future__ import annotations

import csv
from datetime import datetime, timedelta
import json
import os
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

# 1. Forzar modo determinista sin IA ANTES de importar main / ai_engine
os.environ["AI_ENABLED"] = "false"
os.environ["DB_TYPE"] = "sqlite"

BASE_DIR = Path(__file__).resolve().parent
DB_FILE = BASE_DIR / "students.db"
DATOS_DIR = BASE_DIR / "datos_prueba"


def _limpiar_archivos_sqlite() -> bool:
    """Elimina students.db y archivos WAL/SHM si existen. Devuelve True si se borró el archivo principal."""
    borrado_principal = not DB_FILE.exists()
    for sufijo in ("", "-wal", "-shm", "-journal"):
        ruta = Path(f"{DB_FILE}{sufijo}")
        if ruta.exists():
            try:
                ruta.unlink()
                if sufijo == "":
                    borrado_principal = True
            except OSError:
                pass
    return borrado_principal


# Intentar borrar la BD antes de inicializar SQLAlchemy
_DB_BORRADA_EN_DISCO = _limpiar_archivos_sqlite()

import auth  # noqa: E402
import cuestionarios as cuestionarios_svc  # noqa: E402
import cursos as cursos_svc  # noqa: E402
import estudiantes_carga  # noqa: E402
from database import Base, SessionLocal, engine, init_db  # noqa: E402
from main import _procesar_intento_con_idempotencia  # noqa: E402
from models import (  # noqa: E402
    AccountUser,
    Achievement,
    AgentMessage,
    AttemptHistory,
    BannedNickname,
    Cuestionario,
    Curso,
    DailyStreak,
    GameSession,
    Matricula,
    ParticipacionJuego,
    PeriodoAcademico,
    RespuestaJuego,
    StudentProfile,
)
from schemas import CuestionarioIn, PreguntaCuestionarioIn, StudentAttemptRequest  # noqa: E402


# ============ UTILIDADES DETERMINISTAS ============

PASSWORD_DOCENTE = "Docente2026*"
PASSWORD_ESTUDIANTE = "Estud2026*"
FECHA_BASE = datetime(2026, 12, 14, 15, 0, 0)  # Último día de historial previo al 2026-12-15

DESCRIPCIONES_INSIGNIA = {
    "puntuacion_perfecta": "¡Puntuación perfecta! Conseguiste 100 puntos",
    "racha_3_dias": "¡3 días consecutivos de práctica!",
    "racha_7_dias": "¡7 días consecutivos de práctica!",
    "mejora_30pts": "¡Mejora de 30 puntos! Vas cada vez mejor",
    "consistencia": "¡Consistencia! 5 intentos sin bajar de puntaje",
}


def generar_cedula_valida(provincia: int, tercer_digito: int, secuencial: int) -> str:
    """Construye y valida una cédula ecuatoriana de 10 dígitos con módulo 10."""
    base9 = f"{provincia:02d}{tercer_digito}{secuencial:06d}"
    suma = 0
    for i in range(9):
        valor = int(base9[i]) * (2 if i % 2 == 0 else 1)
        suma += valor - 9 if valor > 9 else valor
    verificador = (10 - suma % 10) % 10
    cedula = f"{base9}{verificador}"
    assert estudiantes_carga.validar_cedula(cedula), f"Cédula inválida generada: {cedula}"
    return cedula


def _dt(dias_atras: int, hora: int = 10, minuto: int = 30) -> datetime:
    """Fecha determinista relativa a FECHA_BASE (2026-12-14)."""
    base = FECHA_BASE - timedelta(days=dias_atras)
    return base.replace(hour=hora, minute=minuto, second=0, microsecond=0)


# ============ DEFINICIÓN DEL DATASET ============

DOCENTES_DATA = [
    ("prof.ramirez", "prof.ramirez@colegio.edu.ec", "Matemáticas"),
    ("prof.salazar", "prof.salazar@colegio.edu.ec", "Ciencias Naturales"),
    ("prof.mendoza", "prof.mendoza@colegio.edu.ec", "Lengua y Literatura"),
    ("prof.ortega", "prof.ortega@colegio.edu.ec", "Programación"),
]

# 30 estudiantes realistas: (usuario, nombres, apellidos, provincia, secuencial, perfil_tipo)
ESTUDIANTES_DATA: List[Tuple[str, str, str, int, int, str]] = [
    # --- Matemáticas 10.º A (indices 0..9) ---
    ("sofia.vargas", "Sofía Valentina", "Vargas Cevallos", 17, 241015, "alto_fluido"),
    ("mateo.paredes", "Mateo Alejandro", "Paredes Morales", 9, 318204, "mejora_fuerte"),
    ("camila.torres", "Camila Andrea", "Torres Benítez", 1, 145612, "alto_reflexivo"),
    ("diego.zambrano", "Diego Andrés", "Zambrano Herrera", 13, 409118, "impulsivo"),
    ("valentina.cevallos", "Valentina Isabel", "Cevallos Intriago", 17, 275831, "bloqueado"),
    ("sebastian.ponce", "Sebastián David", "Ponce Andrade", 18, 192344, "bloqueado"),
    ("luciana.quinonez", "Luciana Belén", "Quiñónez Espinoza", 9, 364720, "meseta"),
    ("nicolas.maldonado", "Nicolás Eduardo", "Maldonado Romero", 17, 289405, "descenso"),
    ("isabella.castro", "Isabella Cristina", "Castro Delgado", 7, 158290, "equilibrado"),
    ("emilio.macias", "Emilio José", "Macías Loor", 13, 421907, "sin_actividad"),
    # --- Matemáticas 10.º B (indices 10..15) ---
    ("gabriela.loor", "Gabriela Fernanda", "Loor Caicedo", 9, 382114, "alto_fluido"),
    ("andres.caicedo", "Andrés Felipe", "Caicedo Guerrero", 17, 294510, "mejora_fuerte"),
    ("paula.guerrero", "Paula Estefanía", "Guerrero Proaño", 1, 162308, "impulsivo"),
    ("santiago.proano", "Santiago Javier", "Proaño Chávez", 18, 204815, "meseta"),
    ("renata.chavez", "Renata Carolina", "Chávez Aguilar", 17, 305192, "bloqueado"),
    ("tomas.aguilar", "Tomás Ignacio", "Aguilar Villacís", 6, 118450, "sin_actividad"),
    # --- Ciencias Naturales 9.º B exclusivos (indices 16..21) ---
    ("martina.villacis", "Martina Doménica", "Villacís Jaramillo", 17, 319042, "alto_fluido"),
    ("joaquin.jaramillo", "Joaquín Rafael", "Jaramillo Carrillo", 11, 134780, "mejora_fuerte"),
    ("antonella.carrillo", "Antonella Sofía", "Carrillo Narváez", 9, 391205, "impulsivo"),
    ("benjamin.narvaez", "Benjamín Matías", "Narváez Córdova", 10, 127634, "bloqueado"),
    ("emilia.cordova", "Emilia Alejandra", "Córdova Vega", 1, 174920, "meseta"),
    ("fernando.vega", "Fernando Gabriel", "Vega Salazar", 17, 331809, "sin_actividad"),
    # --- Lengua y Literatura 1.º BGU A exclusivos (indices 22..24) ---
    ("alejandra.rios", "Alejandra Michelle", "Ríos León", 9, 405612, "alto_fluido"),
    ("daniel.leon", "Daniel Esteban", "León Serrano", 18, 219430, "meseta"),
    ("mariana.serrano", "Mariana Lucía", "Serrano Tapia", 17, 348215, "bloqueado"),
    # --- Programación y Lógica 2.º BGU A exclusivos (indices 25..29) ---
    ("esteban.tapia", "Esteban Mauricio", "Tapia Escobar", 17, 356901, "alto_fluido"),
    ("daniela.escobar", "Daniela Paola", "Escobar Mora", 9, 418723, "mejora_fuerte"),
    ("cristobal.mora", "Cristóbal Emilio", "Mora Ortiz", 1, 189340, "meseta"),
    ("ariana.ortiz", "Ariana Nicole", "Ortiz Cárdenas", 13, 439211, "impulsivo"),
    ("felipe.cardenas", "Felipe Adrián", "Cárdenas Brito", 17, 369512, "inactivo_largo"),
]

# Cursos: (clave, nombre, paralelo, periodo_nombre, docente_username, codigo, activo, indices_estudiantes)
CURSOS_DATA = [
    ("mat_10a", "Matemáticas 10.º", "A", "2026-2", "prof.ramirez", "MAT26A", True, list(range(0, 10))),
    ("mat_10b", "Matemáticas 10.º", "B", "2026-2", "prof.ramirez", "MAT26B", True, list(range(10, 16))),
    ("cie_9b", "Ciencias Naturales 9.º", "B", "2026-2", "prof.salazar", "CNA26B", True, [16, 17, 18, 19, 20, 21, 2, 7]),
    ("len_1a", "Lengua y Literatura 1.º BGU", "A", "2026-2", "prof.mendoza", "LEN26A", True, [22, 23, 24, 0, 6, 10, 16]),
    ("prg_2a", "Programación y Lógica 2.º BGU", "A", "2026-2", "prof.ortega", "PRG26A", True, [25, 26, 27, 28, 29, 1, 3]),
    ("mat_9a", "Matemáticas 9.º", "A", "2026-1", "prof.ramirez", "MAT25A", False, [0, 1, 2, 4, 8]),
]

CUESTIONARIOS_DATA: List[Dict[str, Any]] = [
    {
        "clave": "ecuaciones_factorizacion",
        "docente": "prof.ramirez",
        "titulo": "Ecuaciones y Factorización",
        "descripcion": "Evaluación diagnóstica y de refuerzo sobre despeje lineal, signos y factorización algebraica.",
        "materia": "Matemáticas",
        "preguntas": [
            {
                "tema": "Ecuaciones lineales",
                "enunciado": "¿Cuál es la solución de la ecuación 3x - 7 = 14?",
                "opciones": ["x = 5", "x = 7", "x = 21", "x = 3"],
                "correcta_index": 1,
            },
            {
                "tema": "Despeje",
                "enunciado": "Al despejar x en la ecuación 5 - 2x = 13, ¿qué valor se obtiene?",
                "opciones": ["x = 4", "x = -4", "x = 9", "x = -9"],
                "correcta_index": 1,
            },
            {
                "tema": "Factorización",
                "enunciado": "¿Cuál es la factorización correcta de x² - 9?",
                "opciones": ["(x - 9)(x + 1)", "(x - 3)²", "(x - 3)(x + 3)", "(x + 3)²"],
                "correcta_index": 2,
            },
            {
                "tema": "Signos",
                "enunciado": "¿Cuál es el resultado de simplificar -3(2x - 4)?",
                "opciones": ["-6x - 12", "-6x + 12", "6x - 12", "-6x - 4"],
                "correcta_index": 1,
            },
            {
                "tema": "Planteamiento",
                "enunciado": "El doble de un número aumentado en 5 es igual a 19. ¿Qué ecuación representa el enunciado?",
                "opciones": ["2(x + 5) = 19", "2x + 5 = 19", "x/2 + 5 = 19", "2x - 5 = 19"],
                "correcta_index": 1,
            },
            {
                "tema": "Ecuaciones cuadráticas",
                "enunciado": "¿Cuáles son las soluciones de x² - 5x + 6 = 0?",
                "opciones": ["x = -2 y x = -3", "x = 1 y x = 6", "x = 2 y x = 3", "x = -1 y x = 6"],
                "correcta_index": 2,
            },
        ],
    },
    {
        "clave": "fracciones_proporciones",
        "docente": "prof.ramirez",
        "titulo": "Fracciones y Proporciones",
        "descripcion": "Práctica de operaciones con fracciones, razones, proporciones y porcentajes cotidianos.",
        "materia": "Matemáticas",
        "preguntas": [
            {
                "tema": "Fracciones equivalentes",
                "enunciado": "¿Qué fracción es equivalente a 3/4?",
                "opciones": ["6/12", "9/12", "12/15", "6/10"],
                "correcta_index": 1,
            },
            {
                "tema": "Operaciones con fracciones",
                "enunciado": "¿Cuál es el resultado de 2/3 + 1/6?",
                "opciones": ["3/9", "5/6", "3/6", "1/2"],
                "correcta_index": 1,
            },
            {
                "tema": "Proporcionalidad directa",
                "enunciado": "Si 4 cuadernos cuestan $6, ¿cuánto costarán 10 cuadernos al mismo precio?",
                "opciones": ["$12", "$14", "$15", "$16"],
                "correcta_index": 2,
            },
            {
                "tema": "Regla de tres",
                "enunciado": "Un vehículo recorre 180 km en 3 horas a velocidad constante. ¿Cuántos km recorrerá en 5 horas?",
                "opciones": ["240 km", "270 km", "300 km", "360 km"],
                "correcta_index": 2,
            },
            {
                "tema": "Porcentajes",
                "enunciado": "¿Cuál es el 15% de 200?",
                "opciones": ["15", "25", "30", "45"],
                "correcta_index": 2,
            },
        ],
    },
    {
        "clave": "celula_cuerpo",
        "docente": "prof.salazar",
        "titulo": "Célula y Sistemas del Cuerpo Humano",
        "descripcion": "Repaso de biología celular y funciones principales de los sistemas humanos.",
        "materia": "Ciencias Naturales",
        "preguntas": [
            {
                "tema": "Estructura celular",
                "enunciado": "¿Qué estructura rodea y controla el paso de sustancias hacia dentro y fuera de la célula?",
                "opciones": ["Membrana plasmática", "Ribosoma", "Vacuola", "Centriolo"],
                "correcta_index": 0,
            },
            {
                "tema": "Orgánulos celulares",
                "enunciado": "¿Cuál es el orgánulo encargado principalmente de producir energía (ATP) mediante la respiración celular?",
                "opciones": ["Aparato de Golgi", "Mitocondria", "Lisosoma", "Núcleo"],
                "correcta_index": 1,
            },
            {
                "tema": "Sistema digestivo",
                "enunciado": "¿En qué órgano se absorbe la mayor parte de los nutrientes hacia la sangre?",
                "opciones": ["Estómago", "Esófago", "Intestino delgado", "Intestino grueso"],
                "correcta_index": 2,
            },
            {
                "tema": "Sistema circulatorio",
                "enunciado": "¿Qué vasos sanguíneos llevan la sangre desde el corazón hacia el resto del cuerpo?",
                "opciones": ["Venas", "Arterias", "Capilares linfáticos", "Bronquios"],
                "correcta_index": 1,
            },
            {
                "tema": "Sistema respiratorio",
                "enunciado": "¿Dónde ocurre el intercambio de oxígeno y dióxido de carbono en los pulmones?",
                "opciones": ["Tráquea", "Laringe", "Alvéolos", "Diafragma"],
                "correcta_index": 2,
            },
            {
                "tema": "Sistema nervioso",
                "enunciado": "¿Cuál es la unidad funcional básica encargada de transmitir impulsos nerviosos?",
                "opciones": ["Nefrona", "Neurona", "Plaqueta", "Fibra muscular"],
                "correcta_index": 1,
            },
        ],
    },
    {
        "clave": "fuerza_energia",
        "docente": "prof.salazar",
        "titulo": "Fuerza, Movimiento y Energía",
        "descripcion": "Conceptos fundamentales de cinemática, dinámica y conservación de la energía.",
        "materia": "Ciencias Naturales",
        "preguntas": [
            {
                "tema": "Leyes de Newton",
                "enunciado": "¿Qué ley de Newton establece que la fuerza neta es igual al producto de la masa por la aceleración (F = m·a)?",
                "opciones": ["Primera ley", "Segunda ley", "Tercera ley", "Ley de gravitación"],
                "correcta_index": 1,
            },
            {
                "tema": "Velocidad y aceleración",
                "enunciado": "Si un ciclista recorre 120 metros en 10 segundos a velocidad constante, ¿cuál es su rapidez?",
                "opciones": ["10 m/s", "12 m/s", "120 m/s", "1,2 m/s"],
                "correcta_index": 1,
            },
            {
                "tema": "Energía cinética",
                "enunciado": "¿De qué dos magnitudes depende la energía cinética de un objeto en movimiento?",
                "opciones": ["Masa y altura", "Masa y velocidad", "Fuerza y tiempo", "Peso y volumen"],
                "correcta_index": 1,
            },
            {
                "tema": "Energía potencial",
                "enunciado": "¿En qué punto tiene mayor energía potencial gravitatoria una pelota lanzada verticalmente hacia arriba?",
                "opciones": ["Al salir de la mano", "A la mitad del ascenso", "En su punto más alto", "Al tocar el suelo"],
                "correcta_index": 2,
            },
            {
                "tema": "Unidades físicas",
                "enunciado": "¿Cuál es la unidad de medida de la fuerza en el Sistema Internacional (SI)?",
                "opciones": ["Joule (J)", "Watt (W)", "Newton (N)", "Pascal (Pa)"],
                "correcta_index": 2,
            },
        ],
    },
    {
        "clave": "comprension_ortografia",
        "docente": "prof.mendoza",
        "titulo": "Comprensión Lectora y Ortografía",
        "descripcion": "Identificación de ideas principales, conectores discursivos y reglas de acentuación.",
        "materia": "Lengua y Literatura",
        "preguntas": [
            {
                "tema": "Idea principal",
                "enunciado": "¿Qué distingue a la idea principal de un párrafo frente a las ideas secundarias?",
                "opciones": [
                    "Siempre aparece en la última oración",
                    "Resume el planteamiento central sin el cual el párrafo pierde sentido",
                    "Contiene únicamente ejemplos y cifras",
                    "Debe incluir una cita textual obligatoria",
                ],
                "correcta_index": 1,
            },
            {
                "tema": "Tildación",
                "enunciado": "¿Cuál de las siguientes palabras es esdrújula y debe llevar tilde siempre?",
                "opciones": ["árbol", "canción", "brújula", "pared"],
                "correcta_index": 2,
            },
            {
                "tema": "Conectores lógicos",
                "enunciado": "¿Qué conector expresa una relación de oposición o contraste entre dos ideas?",
                "opciones": ["Además", "Sin embargo", "Por lo tanto", "En primer lugar"],
                "correcta_index": 1,
            },
            {
                "tema": "Figuras literarias",
                "enunciado": "En la frase «Tus palabras son un faro en la tormenta», ¿qué figura literaria se emplea?",
                "opciones": ["Metáfora", "Onomatopeya", "Anáfora", "Hipérbaton"],
                "correcta_index": 0,
            },
            {
                "tema": "Puntuación",
                "enunciado": "¿Qué signo se utiliza para separar elementos de una enumeración cuando alguno ya contiene comas internas?",
                "opciones": ["Dos puntos", "Punto y coma", "Guion corto", "Comillas"],
                "correcta_index": 1,
            },
        ],
    },
    {
        "clave": "algoritmos_python",
        "docente": "prof.ortega",
        "titulo": "Fundamentos de Algoritmos y Python",
        "descripcion": "Evaluación sobre tipos de datos, condicionales, ciclos, listas y funciones en Python.",
        "materia": "Programación",
        "preguntas": [
            {
                "tema": "Variables y tipos",
                "enunciado": "En Python, ¿qué tipo de dato devuelve la expresión type(3.14)?",
                "opciones": ["int", "float", "str", "bool"],
                "correcta_index": 1,
            },
            {
                "tema": "Condicionales",
                "enunciado": "¿Qué operador compara si dos valores son iguales en Python?",
                "opciones": ["=", "==", "!=", ":="],
                "correcta_index": 1,
            },
            {
                "tema": "Bucles while",
                "enunciado": "¿Qué ocurre si la condición de un ciclo while nunca se vuelve falsa?",
                "opciones": [
                    "Python termina el ciclo tras 100 vueltas",
                    "Se produce un bucle infinito",
                    "Se ejecuta exactamente una vez",
                    "Lanza SyntaxError antes de iniciar",
                ],
                "correcta_index": 1,
            },
            {
                "tema": "Bucles for",
                "enunciado": "¿Qué secuencia de números genera range(1, 5) en Python?",
                "opciones": ["1, 2, 3, 4, 5", "0, 1, 2, 3, 4", "1, 2, 3, 4", "2, 3, 4, 5"],
                "correcta_index": 2,
            },
            {
                "tema": "Funciones",
                "enunciado": "¿Qué palabra clave se usa en Python para definir una función?",
                "opciones": ["function", "func", "def", "lambda_def"],
                "correcta_index": 2,
            },
            {
                "tema": "Listas en Python",
                "enunciado": "Si notas = [80, 90, 75], ¿qué valor devuelve notas[1]?",
                "opciones": ["80", "90", "75", "Error de índice"],
                "correcta_index": 1,
            },
        ],
    },
]

PALABRAS_PROHIBIDAS_DATA = ["tonto", "grosero", "spammer"]


# ============ HISTORIAL DE INTENTOS Y PARTIDAS ============

def _construir_intentos_base() -> Dict[str, List[Dict[str, Any]]]:
    """
    Devuelve intentos manuales y de carga masiva por `usuario`.
    Los intentos `juego_en_vivo` se añaden desde las 3 partidas terminadas y luego
    todo se ordena cronológicamente por `fecha` antes de procesarse.
    """
    # Cada intento: {dias_atras, hora, materia, tema, puntaje, tiempo, errores, origen}
    plan: Dict[str, List[Dict[str, Any]]] = {
        # --- Mat 10A ---
        "sofia.vargas": [
            {"dias": 22, "hora": 9, "materia": "Matemáticas", "tema": "Ecuaciones lineales", "puntaje": 88, "tiempo": 48.0, "errores": None, "origen": "carga_masiva"},
            {"dias": 16, "hora": 10, "materia": "Lengua y Literatura", "tema": "Comprensión lectora", "puntaje": 92, "tiempo": 52.0, "errores": None, "origen": None},
            {"dias": 11, "hora": 10, "materia": "Matemáticas", "tema": "Factorización", "puntaje": 91, "tiempo": 44.0, "errores": None, "origen": None},
            {"dias": 6, "hora": 11, "materia": "Matemáticas", "tema": "Fracciones algebraicas", "puntaje": 95, "tiempo": 41.0, "errores": None, "origen": "carga_masiva"},
            {"dias": 3, "hora": 15, "materia": "Lengua y Literatura", "tema": "Ortografía y tildación", "puntaje": 96, "tiempo": 39.0, "errores": None, "origen": None},
            # + juego_en_vivo día 2 (100 pts) -> 5 intentos crecientes en Matemáticas + 100 perfecto!
            {"dias": 0, "hora": 16, "materia": "Matemáticas", "tema": "Ecuaciones cuadráticas", "puntaje": 100, "tiempo": 37.5, "errores": None, "origen": None},
        ],
        "mateo.paredes": [
            {"dias": 23, "hora": 9, "materia": "Matemáticas", "tema": "Ecuaciones lineales", "puntaje": 44, "tiempo": 78.0, "errores": ["Signos", "Despeje"], "origen": "carga_masiva"},
            {"dias": 17, "hora": 11, "materia": "Matemáticas", "tema": "Despeje", "puntaje": 48, "tiempo": 72.0, "errores": ["Despeje"], "origen": None},
            {"dias": 11, "hora": 10, "materia": "Matemáticas", "tema": "Factorización", "puntaje": 80, "tiempo": 56.0, "errores": None, "origen": None},  # +32 pts -> mejora_30pts
            {"dias": 6, "hora": 14, "materia": "Programación", "tema": "Condicionales", "puntaje": 82, "tiempo": 51.0, "errores": None, "origen": "carga_masiva"},
            # + juego_en_vivo Mat día 2 (83 pts) y Prog día 1 (83 pts)
            {"dias": 0, "hora": 15, "materia": "Matemáticas", "tema": "Ecuaciones cuadráticas", "puntaje": 91, "tiempo": 49.0, "errores": None, "origen": None},
        ],
        "camila.torres": [
            {"dias": 21, "hora": 9, "materia": "Matemáticas", "tema": "Ecuaciones lineales", "puntaje": 86, "tiempo": 124.0, "errores": None, "origen": "carga_masiva"},
            {"dias": 15, "hora": 10, "materia": "Ciencias Naturales", "tema": "Estructura celular", "puntaje": 90, "tiempo": 122.0, "errores": None, "origen": None},
            {"dias": 9, "hora": 11, "materia": "Matemáticas", "tema": "Factorización", "puntaje": 92, "tiempo": 130.0, "errores": None, "origen": None},
            {"dias": 5, "hora": 10, "materia": "Matemáticas", "tema": "Fracciones algebraicas", "puntaje": 95, "tiempo": 128.0, "errores": None, "origen": "carga_masiva"},
            # + juego_en_vivo Ciencias día 3 (83) y Mat día 2 (83) -> promedio > 90s para perfil reflexivo
            {"dias": 0, "hora": 14, "materia": "Matemáticas", "tema": "Ecuaciones cuadráticas", "puntaje": 98, "tiempo": 136.0, "errores": None, "origen": None},
        ],
        "diego.zambrano": [
            {"dias": 21, "hora": 9, "materia": "Matemáticas", "tema": "Ecuaciones lineales", "puntaje": 42, "tiempo": 11.5, "errores": ["Signos", "Lectura apresurada"], "origen": "carga_masiva"},
            {"dias": 16, "hora": 10, "materia": "Matemáticas", "tema": "Despeje", "puntaje": 38, "tiempo": 10.2, "errores": ["Signos", "Lectura apresurada"], "origen": None},
            {"dias": 10, "hora": 11, "materia": "Programación", "tema": "Condicionales", "puntaje": 46, "tiempo": 13.0, "errores": ["Lectura apresurada"], "origen": "carga_masiva"},
            {"dias": 5, "hora": 14, "materia": "Matemáticas", "tema": "Factorización", "puntaje": 52, "tiempo": 14.5, "errores": ["Signos", "Lectura apresurada"], "origen": None},
            # + juego_en_vivo Mat día 2 (50 pts) y Prog día 1 (50 pts)
            {"dias": 0, "hora": 12, "materia": "Matemáticas", "tema": "Planteamiento", "puntaje": 45, "tiempo": 12.0, "errores": ["Signos", "Lectura apresurada"], "origen": None},
        ],
        "valentina.cevallos": [
            {"dias": 22, "hora": 10, "materia": "Matemáticas", "tema": "Ecuaciones lineales", "puntaje": 34, "tiempo": 138.0, "errores": ["Despeje", "Planteamiento"], "origen": "carga_masiva"},
            {"dias": 16, "hora": 11, "materia": "Matemáticas", "tema": "Despeje", "puntaje": 30, "tiempo": 149.0, "errores": ["Despeje", "Planteamiento"], "origen": None},
            {"dias": 11, "hora": 9, "materia": "Matemáticas", "tema": "Factorización", "puntaje": 38, "tiempo": 132.0, "errores": ["Despeje", "Factorización"], "origen": "carga_masiva"},
            {"dias": 6, "hora": 15, "materia": "Matemáticas", "tema": "Planteamiento", "puntaje": 42, "tiempo": 144.0, "errores": ["Despeje", "Planteamiento"], "origen": None},
            # + juego_en_vivo Mat día 2 (33 pts)
            {"dias": 0, "hora": 11, "materia": "Matemáticas", "tema": "Despeje", "puntaje": 36, "tiempo": 152.0, "errores": ["Despeje", "Planteamiento"], "origen": None},
        ],
        "sebastian.ponce": [
            {"dias": 20, "hora": 9, "materia": "Matemáticas", "tema": "Ecuaciones lineales", "puntaje": 40, "tiempo": 128.0, "errores": ["Despeje", "Planteamiento"], "origen": "carga_masiva"},
            {"dias": 14, "hora": 10, "materia": "Matemáticas", "tema": "Despeje", "puntaje": 36, "tiempo": 136.0, "errores": ["Despeje", "Planteamiento"], "origen": None},
            {"dias": 9, "hora": 11, "materia": "Matemáticas", "tema": "Factorización", "puntaje": 44, "tiempo": 124.0, "errores": ["Factorización", "Despeje"], "origen": "carga_masiva"},
            {"dias": 4, "hora": 16, "materia": "Matemáticas", "tema": "Planteamiento", "puntaje": 48, "tiempo": 141.0, "errores": ["Despeje", "Planteamiento"], "origen": None},
            # + juego_en_vivo Mat día 2 (33 pts)
            {"dias": 1, "hora": 15, "materia": "Matemáticas", "tema": "Factorización", "puntaje": 42, "tiempo": 135.0, "errores": ["Despeje", "Factorización"], "origen": None},
        ],
        "luciana.quinonez": [
            {"dias": 21, "hora": 10, "materia": "Matemáticas", "tema": "Ecuaciones lineales", "puntaje": 68, "tiempo": 58.0, "errores": ["Factorización"], "origen": "carga_masiva"},
            {"dias": 15, "hora": 11, "materia": "Lengua y Literatura", "tema": "Idea principal", "puntaje": 72, "tiempo": 61.0, "errores": ["Conectores lógicos"], "origen": None},
            {"dias": 10, "hora": 9, "materia": "Matemáticas", "tema": "Factorización", "puntaje": 62, "tiempo": 64.0, "errores": ["Factorización"], "origen": "carga_masiva"},
            {"dias": 5, "hora": 14, "materia": "Matemáticas", "tema": "Fracciones algebraicas", "puntaje": 66, "tiempo": 59.0, "errores": ["Fracciones algebraicas"], "origen": None},
            # + juego_en_vivo Mat día 2 (67 pts)
            {"dias": 0, "hora": 13, "materia": "Matemáticas", "tema": "Factorización", "puntaje": 70, "tiempo": 55.0, "errores": ["Factorización"], "origen": None},
        ],
        "nicolas.maldonado": [
            {"dias": 22, "hora": 9, "materia": "Matemáticas", "tema": "Ecuaciones lineales", "puntaje": 78, "tiempo": 52.0, "errores": None, "origen": "carga_masiva"},
            {"dias": 16, "hora": 10, "materia": "Ciencias Naturales", "tema": "Estructura celular", "puntaje": 80, "tiempo": 49.0, "errores": None, "origen": None},
            {"dias": 10, "hora": 11, "materia": "Matemáticas", "tema": "Factorización", "puntaje": 74, "tiempo": 58.0, "errores": ["Factorización"], "origen": "carga_masiva"},
            {"dias": 5, "hora": 15, "materia": "Matemáticas", "tema": "Despeje", "puntaje": 58, "tiempo": 65.0, "errores": ["Signos", "Despeje"], "origen": None},
            # + juego_en_vivo Ciencias día 3 (50 pts) y Mat día 2 (50 pts)
            {"dias": 0, "hora": 10, "materia": "Matemáticas", "tema": "Ecuaciones cuadráticas", "puntaje": 44, "tiempo": 71.0, "errores": ["Factorización", "Signos"], "origen": None},
        ],
        "isabella.castro": [
            {"dias": 20, "hora": 9, "materia": "Matemáticas", "tema": "Ecuaciones lineales", "puntaje": 74, "tiempo": 54.0, "errores": ["Signos"], "origen": "carga_masiva"},
            {"dias": 14, "hora": 11, "materia": "Matemáticas", "tema": "Fracciones", "puntaje": 78, "tiempo": 50.0, "errores": None, "origen": None},
            {"dias": 8, "hora": 10, "materia": "Matemáticas", "tema": "Factorización", "puntaje": 80, "tiempo": 48.0, "errores": None, "origen": "carga_masiva"},
            # + juego_en_vivo Mat día 2 (83 pts)
            {"dias": 0, "hora": 14, "materia": "Matemáticas", "tema": "Ecuaciones cuadráticas", "puntaje": 85, "tiempo": 46.0, "errores": None, "origen": None},
        ],
        # emilio.macias -> 0 intentos ("sin_actividad")

        # --- Mat 10B ---
        "gabriela.loor": [
            {"dias": 21, "hora": 9, "materia": "Matemáticas", "tema": "Fracciones", "puntaje": 88, "tiempo": 46.0, "errores": None, "origen": "carga_masiva"},
            {"dias": 15, "hora": 10, "materia": "Matemáticas", "tema": "Proporciones", "puntaje": 90, "tiempo": 44.0, "errores": None, "origen": None},
            {"dias": 10, "hora": 11, "materia": "Lengua y Literatura", "tema": "Comprensión lectora", "puntaje": 94, "tiempo": 49.0, "errores": None, "origen": None},
            {"dias": 6, "hora": 14, "materia": "Matemáticas", "tema": "Regla de tres", "puntaje": 94, "tiempo": 42.0, "errores": None, "origen": "carga_masiva"},
            {"dias": 3, "hora": 15, "materia": "Matemáticas", "tema": "Porcentajes", "puntaje": 96, "tiempo": 38.0, "errores": None, "origen": None},
            {"dias": 0, "hora": 16, "materia": "Matemáticas", "tema": "Ecuaciones lineales", "puntaje": 100, "tiempo": 36.0, "errores": None, "origen": None},
        ],
        "andres.caicedo": [
            {"dias": 22, "hora": 9, "materia": "Matemáticas", "tema": "Fracciones", "puntaje": 45, "tiempo": 74.0, "errores": ["Fracciones", "Signos"], "origen": "carga_masiva"},
            {"dias": 16, "hora": 10, "materia": "Matemáticas", "tema": "Proporciones", "puntaje": 50, "tiempo": 68.0, "errores": ["Proporciones"], "origen": None},
            {"dias": 10, "hora": 11, "materia": "Matemáticas", "tema": "Regla de tres", "puntaje": 82, "tiempo": 54.0, "errores": None, "origen": None},  # +32 pts
            {"dias": 5, "hora": 14, "materia": "Programación", "tema": "Variables y tipos", "puntaje": 85, "tiempo": 49.0, "errores": None, "origen": "carga_masiva"},
            {"dias": 1, "hora": 15, "materia": "Matemáticas", "tema": "Porcentajes", "puntaje": 88, "tiempo": 45.0, "errores": None, "origen": None},
        ],
        "paula.guerrero": [
            {"dias": 20, "hora": 9, "materia": "Matemáticas", "tema": "Fracciones", "puntaje": 44, "tiempo": 12.0, "errores": ["Signos", "Lectura apresurada"], "origen": "carga_masiva"},
            {"dias": 13, "hora": 10, "materia": "Matemáticas", "tema": "Proporciones", "puntaje": 40, "tiempo": 11.0, "errores": ["Signos", "Lectura apresurada"], "origen": None},
            {"dias": 7, "hora": 11, "materia": "Matemáticas", "tema": "Regla de tres", "puntaje": 54, "tiempo": 15.0, "errores": ["Lectura apresurada"], "origen": "carga_masiva"},
            {"dias": 1, "hora": 14, "materia": "Matemáticas", "tema": "Porcentajes", "puntaje": 48, "tiempo": 13.5, "errores": ["Signos", "Lectura apresurada"], "origen": None},
        ],
        "santiago.proano": [
            {"dias": 19, "hora": 10, "materia": "Matemáticas", "tema": "Fracciones", "puntaje": 64, "tiempo": 62.0, "errores": ["Fracciones"], "origen": "carga_masiva"},
            {"dias": 13, "hora": 11, "materia": "Matemáticas", "tema": "Proporciones", "puntaje": 68, "tiempo": 58.0, "errores": ["Proporciones"], "origen": None},
            {"dias": 6, "hora": 9, "materia": "Matemáticas", "tema": "Regla de tres", "puntaje": 70, "tiempo": 56.0, "errores": ["Proporciones"], "origen": "carga_masiva"},
            {"dias": 1, "hora": 15, "materia": "Matemáticas", "tema": "Porcentajes", "puntaje": 66, "tiempo": 60.0, "errores": ["Fracciones"], "origen": None},
        ],
        "renata.chavez": [
            {"dias": 21, "hora": 9, "materia": "Matemáticas", "tema": "Fracciones", "puntaje": 35, "tiempo": 134.0, "errores": ["Despeje", "Planteamiento"], "origen": "carga_masiva"},
            {"dias": 14, "hora": 11, "materia": "Matemáticas", "tema": "Proporciones", "puntaje": 32, "tiempo": 146.0, "errores": ["Despeje", "Planteamiento"], "origen": None},
            {"dias": 8, "hora": 10, "materia": "Matemáticas", "tema": "Regla de tres", "puntaje": 42, "tiempo": 128.0, "errores": ["Planteamiento"], "origen": "carga_masiva"},
            {"dias": 2, "hora": 14, "materia": "Matemáticas", "tema": "Porcentajes", "puntaje": 39, "tiempo": 139.0, "errores": ["Despeje", "Planteamiento"], "origen": None},
        ],
        # tomas.aguilar -> 0 intentos ("sin_actividad")

        # --- Ciencias Naturales 9B ---
        "martina.villacis": [
            {"dias": 22, "hora": 9, "materia": "Ciencias Naturales", "tema": "Estructura celular", "puntaje": 90, "tiempo": 45.0, "errores": None, "origen": "carga_masiva"},
            {"dias": 16, "hora": 10, "materia": "Ciencias Naturales", "tema": "Sistema digestivo", "puntaje": 92, "tiempo": 43.0, "errores": None, "origen": None},
            {"dias": 10, "hora": 11, "materia": "Lengua y Literatura", "tema": "Comprensión lectora", "puntaje": 95, "tiempo": 47.0, "errores": None, "origen": None},
            {"dias": 6, "hora": 14, "materia": "Ciencias Naturales", "tema": "Leyes de Newton", "puntaje": 96, "tiempo": 41.0, "errores": None, "origen": "carga_masiva"},
            # + juego_en_vivo Ciencias día 3 (100 pts)
            {"dias": 0, "hora": 15, "materia": "Ciencias Naturales", "tema": "Energía mecánica", "puntaje": 100, "tiempo": 39.0, "errores": None, "origen": None},
        ],
        "joaquin.jaramillo": [
            {"dias": 21, "hora": 9, "materia": "Ciencias Naturales", "tema": "Estructura celular", "puntaje": 44, "tiempo": 76.0, "errores": ["Orgánulos celulares"], "origen": "carga_masiva"},
            {"dias": 15, "hora": 10, "materia": "Ciencias Naturales", "tema": "Sistema digestivo", "puntaje": 48, "tiempo": 71.0, "errores": ["Orgánulos celulares"], "origen": None},
            {"dias": 9, "hora": 11, "materia": "Ciencias Naturales", "tema": "Leyes de Newton", "puntaje": 80, "tiempo": 55.0, "errores": None, "origen": None},  # +32 pts
            # + juego_en_vivo Ciencias día 3 (83 pts)
            {"dias": 0, "hora": 13, "materia": "Ciencias Naturales", "tema": "Energía mecánica", "puntaje": 88, "tiempo": 50.0, "errores": None, "origen": None},
        ],
        "antonella.carrillo": [
            {"dias": 20, "hora": 9, "materia": "Ciencias Naturales", "tema": "Estructura celular", "puntaje": 45, "tiempo": 11.0, "errores": ["Lectura apresurada", "Unidades físicas"], "origen": "carga_masiva"},
            {"dias": 14, "hora": 10, "materia": "Ciencias Naturales", "tema": "Leyes de Newton", "puntaje": 42, "tiempo": 10.5, "errores": ["Lectura apresurada", "Unidades físicas"], "origen": None},
            {"dias": 8, "hora": 11, "materia": "Ciencias Naturales", "tema": "Energía mecánica", "puntaje": 52, "tiempo": 14.0, "errores": ["Lectura apresurada"], "origen": "carga_masiva"},
            # + juego_en_vivo Ciencias día 3 (50 pts)
            {"dias": 1, "hora": 15, "materia": "Ciencias Naturales", "tema": "Sistema circulatorio", "puntaje": 48, "tiempo": 12.5, "errores": ["Lectura apresurada", "Unidades físicas"], "origen": None},
        ],
        "benjamin.narvaez": [
            {"dias": 21, "hora": 9, "materia": "Ciencias Naturales", "tema": "Estructura celular", "puntaje": 36, "tiempo": 132.0, "errores": ["Orgánulos celulares", "Leyes de Newton"], "origen": "carga_masiva"},
            {"dias": 14, "hora": 10, "materia": "Ciencias Naturales", "tema": "Leyes de Newton", "puntaje": 34, "tiempo": 145.0, "errores": ["Orgánulos celulares", "Leyes de Newton"], "origen": None},
            {"dias": 7, "hora": 11, "materia": "Ciencias Naturales", "tema": "Energía mecánica", "puntaje": 44, "tiempo": 129.0, "errores": ["Leyes de Newton"], "origen": "carga_masiva"},
            # + juego_en_vivo Ciencias día 3 (33 pts)
            {"dias": 1, "hora": 14, "materia": "Ciencias Naturales", "tema": "Orgánulos celulares", "puntaje": 40, "tiempo": 141.0, "errores": ["Orgánulos celulares", "Leyes de Newton"], "origen": None},
        ],
        "emilia.cordova": [
            {"dias": 19, "hora": 10, "materia": "Ciencias Naturales", "tema": "Estructura celular", "puntaje": 68, "tiempo": 60.0, "errores": ["Energía mecánica"], "origen": "carga_masiva"},
            {"dias": 13, "hora": 11, "materia": "Ciencias Naturales", "tema": "Leyes de Newton", "puntaje": 64, "tiempo": 63.0, "errores": ["Energía mecánica"], "origen": None},
            {"dias": 7, "hora": 9, "materia": "Ciencias Naturales", "tema": "Energía mecánica", "puntaje": 70, "tiempo": 57.0, "errores": ["Energía mecánica"], "origen": "carga_masiva"},
            # + juego_en_vivo Ciencias día 3 (67 pts)
            {"dias": 1, "hora": 16, "materia": "Ciencias Naturales", "tema": "Sistema respiratorio", "puntaje": 74, "tiempo": 54.0, "errores": None, "origen": None},
        ],
        # fernando.vega -> 0 intentos ("sin_actividad")

        # --- Lengua y Literatura 1BGU A ---
        "alejandra.rios": [
            {"dias": 20, "hora": 9, "materia": "Lengua y Literatura", "tema": "Idea principal", "puntaje": 86, "tiempo": 51.0, "errores": None, "origen": "carga_masiva"},
            {"dias": 14, "hora": 10, "materia": "Lengua y Literatura", "tema": "Tildación", "puntaje": 90, "tiempo": 47.0, "errores": None, "origen": None},
            {"dias": 8, "hora": 11, "materia": "Lengua y Literatura", "tema": "Conectores lógicos", "puntaje": 92, "tiempo": 45.0, "errores": None, "origen": "carga_masiva"},
            {"dias": 3, "hora": 14, "materia": "Lengua y Literatura", "tema": "Figuras literarias", "puntaje": 95, "tiempo": 42.0, "errores": None, "origen": None},
            {"dias": 0, "hora": 15, "materia": "Lengua y Literatura", "tema": "Puntuación", "puntaje": 96, "tiempo": 40.0, "errores": None, "origen": None},
        ],
        "daniel.leon": [
            {"dias": 19, "hora": 10, "materia": "Lengua y Literatura", "tema": "Idea principal", "puntaje": 66, "tiempo": 61.0, "errores": ["Tildación"], "origen": "carga_masiva"},
            {"dias": 13, "hora": 11, "materia": "Lengua y Literatura", "tema": "Tildación", "puntaje": 62, "tiempo": 65.0, "errores": ["Tildación", "Conectores lógicos"], "origen": None},
            {"dias": 7, "hora": 9, "materia": "Lengua y Literatura", "tema": "Conectores lógicos", "puntaje": 70, "tiempo": 58.0, "errores": ["Conectores lógicos"], "origen": "carga_masiva"},
            {"dias": 1, "hora": 14, "materia": "Lengua y Literatura", "tema": "Puntuación", "puntaje": 68, "tiempo": 59.0, "errores": ["Tildación"], "origen": None},
        ],
        "mariana.serrano": [
            {"dias": 21, "hora": 9, "materia": "Lengua y Literatura", "tema": "Idea principal", "puntaje": 40, "tiempo": 124.0, "errores": ["Idea principal", "Acentuación"], "origen": "carga_masiva"},
            {"dias": 15, "hora": 10, "materia": "Lengua y Literatura", "tema": "Tildación", "puntaje": 38, "tiempo": 138.0, "errores": ["Idea principal", "Acentuación"], "origen": None},
            {"dias": 9, "hora": 11, "materia": "Programación", "tema": "Bucles while", "puntaje": 44, "tiempo": 129.0, "errores": ["Bucles while"], "origen": "carga_masiva"},
            {"dias": 4, "hora": 15, "materia": "Lengua y Literatura", "tema": "Conectores lógicos", "puntaje": 46, "tiempo": 131.0, "errores": ["Idea principal", "Acentuación"], "origen": None},
            {"dias": 1, "hora": 10, "materia": "Lengua y Literatura", "tema": "Figuras literarias", "puntaje": 42, "tiempo": 135.0, "errores": ["Idea principal", "Acentuación"], "origen": None},
        ],

        # --- Programación y Lógica 2BGU A ---
        "esteban.tapia": [
            {"dias": 22, "hora": 9, "materia": "Programación", "tema": "Variables y tipos", "puntaje": 92, "tiempo": 40.0, "errores": None, "origen": "carga_masiva"},
            {"dias": 16, "hora": 10, "materia": "Programación", "tema": "Condicionales", "puntaje": 94, "tiempo": 38.0, "errores": None, "origen": None},
            {"dias": 10, "hora": 11, "materia": "Programación", "tema": "Bucles while", "puntaje": 96, "tiempo": 37.0, "errores": None, "origen": "carga_masiva"},
            {"dias": 5, "hora": 14, "materia": "Programación", "tema": "Funciones", "puntaje": 98, "tiempo": 35.0, "errores": None, "origen": None},
            # + juego_en_vivo Prog día 1 (100 pts)
            {"dias": 0, "hora": 16, "materia": "Programación", "tema": "Listas en Python", "puntaje": 100, "tiempo": 34.0, "errores": None, "origen": None},
        ],
        "daniela.escobar": [
            {"dias": 21, "hora": 9, "materia": "Programación", "tema": "Variables y tipos", "puntaje": 46, "tiempo": 72.0, "errores": ["Condicionales", "Bucles while"], "origen": "carga_masiva"},
            {"dias": 15, "hora": 10, "materia": "Programación", "tema": "Condicionales", "puntaje": 50, "tiempo": 66.0, "errores": ["Bucles while"], "origen": None},
            {"dias": 9, "hora": 11, "materia": "Programación", "tema": "Bucles while", "puntaje": 82, "tiempo": 52.0, "errores": None, "origen": None},  # +32 pts
            # + juego_en_vivo Prog día 1 (83 pts)
            {"dias": 0, "hora": 15, "materia": "Programación", "tema": "Funciones", "puntaje": 88, "tiempo": 47.0, "errores": None, "origen": None},
        ],
        "cristobal.mora": [
            {"dias": 19, "hora": 10, "materia": "Programación", "tema": "Variables y tipos", "puntaje": 66, "tiempo": 58.0, "errores": ["Bucles while"], "origen": "carga_masiva"},
            {"dias": 13, "hora": 11, "materia": "Programación", "tema": "Condicionales", "puntaje": 64, "tiempo": 61.0, "errores": ["Bucles while", "Condicionales"], "origen": None},
            {"dias": 7, "hora": 9, "materia": "Programación", "tema": "Bucles while", "puntaje": 70, "tiempo": 56.0, "errores": ["Bucles while"], "origen": "carga_masiva"},
            # + juego_en_vivo Prog día 1 (67 pts)
            {"dias": 0, "hora": 14, "materia": "Programación", "tema": "Listas en Python", "puntaje": 72, "tiempo": 54.0, "errores": ["Condicionales"], "origen": None},
        ],
        "ariana.ortiz": [
            {"dias": 20, "hora": 9, "materia": "Programación", "tema": "Variables y tipos", "puntaje": 44, "tiempo": 12.0, "errores": ["Lectura apresurada", "Sintaxis Python"], "origen": "carga_masiva"},
            {"dias": 14, "hora": 10, "materia": "Programación", "tema": "Condicionales", "puntaje": 40, "tiempo": 10.5, "errores": ["Lectura apresurada", "Sintaxis Python"], "origen": None},
            {"dias": 8, "hora": 11, "materia": "Programación", "tema": "Bucles while", "puntaje": 50, "tiempo": 14.0, "errores": ["Lectura apresurada"], "origen": "carga_masiva"},
            # + juego_en_vivo Prog día 1 (50 pts)
            {"dias": 0, "hora": 12, "materia": "Programación", "tema": "Funciones", "puntaje": 46, "tiempo": 13.0, "errores": ["Lectura apresurada", "Sintaxis Python"], "origen": None},
        ],
        "felipe.cardenas": [
            # Inactivo desde hace 20 días (>18 días): genera alerta por inactividad en docente
            {"dias": 24, "hora": 9, "materia": "Programación", "tema": "Variables y tipos", "puntaje": 58, "tiempo": 68.0, "errores": ["Sintaxis Python"], "origen": "carga_masiva"},
            {"dias": 22, "hora": 10, "materia": "Programación", "tema": "Condicionales", "puntaje": 55, "tiempo": 72.0, "errores": ["Condicionales", "Sintaxis Python"], "origen": None},
            {"dias": 20, "hora": 11, "materia": "Programación", "tema": "Bucles while", "puntaje": 52, "tiempo": 75.0, "errores": ["Bucles while", "Sintaxis Python"], "origen": None},
        ],
    }
    return plan


# Rachas explícitas (dias_consecutivos, mejor_racha) para sincronizar DailyStreak y logros
RACHAS_OBJETIVO: Dict[str, Tuple[int, int]] = {
    "sofia.vargas": (9, 12),
    "mateo.paredes": (5, 5),
    "camila.torres": (7, 9),
    "diego.zambrano": (2, 3),
    "valentina.cevallos": (1, 2),
    "sebastian.ponce": (1, 2),
    "luciana.quinonez": (3, 4),
    "nicolas.maldonado": (1, 4),
    "isabella.castro": (4, 5),
    "gabriela.loor": (7, 8),
    "andres.caicedo": (4, 4),
    "paula.guerrero": (1, 2),
    "santiago.proano": (2, 3),
    "renata.chavez": (1, 1),
    "martina.villacis": (8, 10),
    "joaquin.jaramillo": (5, 5),
    "antonella.carrillo": (2, 2),
    "benjamin.narvaez": (1, 2),
    "emilia.cordova": (3, 4),
    "alejandra.rios": (6, 7),
    "daniel.leon": (2, 3),
    "mariana.serrano": (1, 2),
    "esteban.tapia": (8, 11),
    "daniela.escobar": (5, 5),
    "cristobal.mora": (3, 3),
    "ariana.ortiz": (2, 2),
    "felipe.cardenas": (0, 3),
}


# 3 partidas terminadas:
# Cada participante: (usuario_o_None, apodo, lista_opciones_elegidas_por_pregunta, tiempos_ms)
PARTIDAS_DATA = [
    {
        "pin": "482910",
        "docente": "prof.ramirez",
        "curso_clave": "mat_10a",
        "cuestionario_clave": "ecuaciones_factorizacion",
        "dias_atras": 2,  # 2026-12-12
        "hora": 10,
        "tiempo_por_pregunta": 20,
        "permitir_invitados": True,
        # Correctas del cuestionario ecuaciones_factorizacion: [1, 1, 2, 1, 1, 2]
        # Pregunta 1 (idx 1, Despeje): correcta=1 ("x = -4"), distractor dominante=0 ("x = 4") -> 6/10 = 60%!
        # Pregunta 2 (idx 2, Factorización): correcta=2 ("(x - 3)(x + 3)"), distractor dominante=1 ("(x - 3)²") -> 5/10 = 50%!
        "participantes": [
            ("sofia.vargas", "SofiV", [1, 1, 2, 1, 1, 2], [4200, 5100, 4800, 3900, 5400, 6100]),
            ("camila.torres", "CamiT", [1, 1, 2, 1, 1, 0], [11200, 12800, 13400, 10500, 14100, 15200]),
            ("mateo.paredes", "MateoP", [1, 0, 2, 1, 1, 2], [6500, 7200, 6900, 5800, 7400, 8100]),
            ("isabella.castro", "IsaC", [1, 1, 1, 1, 1, 2], [7100, 8400, 7800, 6200, 7900, 8500]),
            ("luciana.quinonez", "LuciQ", [1, 0, 1, 1, 1, 2], [8200, 9500, 10100, 7600, 8900, 9800]),
            (None, "Invitado_10A", [1, 0, 2, 1, 0, 2], [7800, 9100, 8400, 7200, 9600, 10200]),
            ("diego.zambrano", "DiegoZ", [1, 0, 1, 0, 1, 2], [2900, 3100, 2800, 2600, 3400, 3200]),
            ("nicolas.maldonado", "NicoM", [1, 0, 1, 1, 0, 0], [9200, 11400, 12100, 8800, 13200, 14500]),
            ("valentina.cevallos", "ValenC", [1, 0, 1, 0, 0, 2], [16800, 18200, 17900, 17400, 18800, 19100]),
            ("sebastian.ponce", "SebaP", [0, 1, 2, 0, 0, 0], [15900, 17500, 18100, 16900, 18400, 17800]),
        ],
    },
    {
        "pin": "735104",
        "docente": "prof.salazar",
        "curso_clave": "cie_9b",
        "cuestionario_clave": "celula_cuerpo",
        "dias_atras": 3,  # 2026-12-11
        "hora": 11,
        "tiempo_por_pregunta": 20,
        "permitir_invitados": False,
        # Correctas de celula_cuerpo: [0, 1, 2, 1, 2, 1]
        # Pregunta 1 (idx 1, Orgánulos celulares): correcta=1 ("Mitocondria"), distractor dominante=3 ("Núcleo") -> 4/7 = 57.1%
        "participantes": [
            ("martina.villacis", "MartiV", [0, 1, 2, 1, 2, 1], [4800, 5200, 5600, 4900, 5100, 5400]),
            ("camila.torres", "CamiT", [0, 1, 2, 1, 2, 0], [10800, 11900, 12500, 11200, 12100, 13400]),
            ("joaquin.jaramillo", "JoaquinJ", [0, 3, 2, 1, 2, 1], [6900, 8100, 7400, 6800, 7900, 7200]),
            ("emilia.cordova", "EmiC", [0, 3, 2, 1, 0, 1], [8500, 9200, 8900, 8100, 9600, 9100]),
            ("antonella.carrillo", "AntoC", [0, 3, 0, 1, 2, 0], [3100, 2900, 3400, 2800, 3200, 3000]),
            ("nicolas.maldonado", "NicoM", [0, 1, 0, 0, 2, 0], [9400, 10200, 11500, 10800, 9900, 11200]),
            ("benjamin.narvaez", "BenjaN", [0, 3, 0, 0, 2, 0], [16400, 17800, 18500, 17200, 16900, 18100]),
        ],
    },
    {
        "pin": "918264",
        "docente": "prof.ortega",
        "curso_clave": "prg_2a",
        "cuestionario_clave": "algoritmos_python",
        "dias_atras": 1,  # 2026-12-13
        "hora": 10,
        "tiempo_por_pregunta": 25,
        "permitir_invitados": False,
        # Correctas de algoritmos_python: [1, 1, 1, 2, 2, 1]
        # Pregunta 2 (idx 2, Bucles while): correcta=1 ("Se produce un bucle infinito"), distractor dominante=0 -> 3/6 = 50%
        "participantes": [
            ("esteban.tapia", "EstebanT", [1, 1, 1, 2, 2, 1], [4100, 3900, 4600, 4400, 3800, 4200]),
            ("mateo.paredes", "MateoP", [1, 1, 1, 2, 2, 0], [6400, 5800, 7200, 6900, 6100, 7500]),
            ("daniela.escobar", "DaniE", [1, 1, 0, 2, 2, 1], [7200, 6800, 8100, 7600, 6900, 7400]),
            ("cristobal.mora", "CrisM", [1, 0, 0, 2, 2, 1], [9100, 10400, 11200, 9800, 8900, 9600]),
            ("diego.zambrano", "DiegoZ", [1, 1, 0, 0, 2, 0], [3200, 2900, 3500, 3100, 2800, 3300]),
            ("ariana.ortiz", "AriO", [1, 0, 1, 0, 2, 0], [3400, 3100, 3600, 2900, 3300, 3000]),
        ],
    },
]


# ============ ARCHIVOS DE CARGA DE PRUEBA ============

NUEVOS_ESTUDIANTES_XLSX = [
    # 8 estudiantes NUEVOS (2 con usuario en blanco para probar autogeneración)
    (17, 1, 512001, "Camila Sofía", "Mendoza Paredes", "camila.mendoza@colegio.edu.ec", "camila.mendoza"),
    (9, 2, 623104, "Sebastián Andrés", "Ortega Salgado", "sebastian.ortega@colegio.edu.ec", "sebastian.ortega"),
    (1, 0, 234512, "María José", "Cordero León", "maria.cordero@colegio.edu.ec", ""),  # autogenerado
    (18, 3, 345621, "David Alejandro", "Paredes Ríos", "david.paredes@colegio.edu.ec", "david.paredes"),
    (13, 4, 456732, "Ana Paula", "Zambrano Vera", "ana.zambrano@colegio.edu.ec", "ana.zambrano"),
    (7, 1, 567843, "Carlos Eduardo", "Espinoza Lara", "carlos.espinoza@colegio.edu.ec", ""),  # autogenerado
    (17, 2, 678954, "Valeria Doménica", "Salazar Flores", "valeria.salazar@colegio.edu.ec", "valeria.salazar"),
    (9, 3, 789065, "José Luis", "Reyes Cedeño", "jose.reyes@colegio.edu.ec", "jose.reyes"),
]

NUEVOS_ESTUDIANTES_CSV = [
    # 5 estudiantes NUEVOS adicionales disjuntos de BD y del .xlsx
    (17, 4, 811203, "Lucía Fernanda", "Gómez Chávez", "lucia.gomez@colegio.edu.ec", "lucia.gomez"),
    (9, 1, 822314, "Martín Gabriel", "Herrera Silva", "martin.herrera@colegio.edu.ec", "martin.herrera"),
    (1, 2, 833425, "Andrea Belén", "Navarro Cruz", "andrea.navarro@colegio.edu.ec", ""),  # autogenerado
    (11, 0, 844536, "Samuel David", "Pacheco Vera", "samuel.pacheco@colegio.edu.ec", "samuel.pacheco"),
    (18, 1, 855647, "Elena Carolina", "Vásquez Muñoz", "elena.vasquez@colegio.edu.ec", "elena.vasquez"),
]


# ============ SIEMBRA DE BASE DE DATOS ============

def _resetear_base() -> None:
    if not _DB_BORRADA_EN_DISCO:
        Base.metadata.drop_all(bind=engine)
    init_db()


def _sembrar_bd() -> Dict[str, Any]:
    _resetear_base()
    db = SessionLocal()
    try:
        # 1. Admin semilla (admin / changeme123)
        auth.seed_admin_if_needed(db)

        # 2. Períodos académicos
        p1 = PeriodoAcademico(
            nombre="2026-1",
            fecha_inicio="2026-01-12",
            fecha_fin="2026-06-19",
            es_vigente=False,
            activo=False,
        )
        p2 = PeriodoAcademico(
            nombre="2026-2",
            fecha_inicio="2026-09-01",
            fecha_fin="2027-02-15",
            es_vigente=True,
            activo=True,
        )
        db.add_all([p1, p2])
        db.commit()
        db.refresh(p1)
        db.refresh(p2)
        periodos_map = {"2026-1": p1, "2026-2": p2}

        # 3. Docentes (4)
        docentes_map: Dict[str, AccountUser] = {}
        for username, correo, _materia in DOCENTES_DATA:
            pw_hash, pw_salt = auth.create_password(PASSWORD_DOCENTE)
            u = AccountUser(
                username=username,
                password_hash=pw_hash,
                password_salt=pw_salt,
                role="docente",
                activo=True,
                correo=correo,
                debe_cambiar_password=False,
            )
            db.add(u)
            db.flush()
            docentes_map[username] = u
        db.commit()

        # 4. Estudiantes (30) con cédulas ecuatorianas válidas y únicas
        estudiantes_map: Dict[str, Dict[str, Any]] = {}
        cedulas_usadas: set[str] = set()
        for idx, (usuario, nombres, apellidos, prov, seq, perfil_tipo) in enumerate(ESTUDIANTES_DATA):
            assert auth.USUARIO_PATRON.match(usuario), f"Usuario inválido: {usuario}"
            tercer = idx % 6
            cedula = generar_cedula_valida(prov, tercer, seq)
            assert cedula not in cedulas_usadas, f"Cédula duplicada: {cedula}"
            cedulas_usadas.add(cedula)

            pw_hash, pw_salt = auth.create_password(PASSWORD_ESTUDIANTE)
            correo = f"{usuario}@colegio.edu.ec"
            nombre_completo = f"{nombres} {apellidos}"
            student_id = auth.student_id_de_usuario(usuario)

            cuenta = AccountUser(
                username=usuario,
                password_hash=pw_hash,
                password_salt=pw_salt,
                role="estudiante",
                activo=True,
                cedula=cedula,
                correo=correo,
                debe_cambiar_password=False,
            )
            perfil = StudentProfile(
                student_id=student_id,
                nombre=nombre_completo,
                nivel_actual="principiante",
                puntos_totales=0,
                racha_dias=0,
                ultima_interaccion=_dt(24, 9, 0),
                fecha_creacion=_dt(25, 8, 0),
            )
            db.add(cuenta)
            db.add(perfil)
            db.flush()
            estudiantes_map[usuario] = {
                "cuenta": cuenta,
                "perfil": perfil,
                "student_id": student_id,
                "usuario": usuario,
                "nombres": nombres,
                "apellidos": apellidos,
                "nombre_completo": nombre_completo,
                "cedula": cedula,
                "correo": correo,
                "perfil_tipo": perfil_tipo,
            }
        db.commit()

        # 5. Cursos (6) y Matrículas
        cursos_map: Dict[str, Curso] = {}
        codigos_usados: set[str] = set()
        for clave, nombre, paralelo, periodo_nom, docente_usr, codigo, activo, indices in CURSOS_DATA:
            assert len(codigo) == cursos_svc.LARGO_CODIGO
            assert all(ch in cursos_svc.ALFABETO_CODIGO for ch in codigo), f"Código inválido: {codigo}"
            assert codigo not in codigos_usados, f"Código duplicado: {codigo}"
            codigos_usados.add(codigo)

            periodo_obj = periodos_map[periodo_nom]
            docente_obj = docentes_map[docente_usr]
            curso = Curso(
                nombre=nombre,
                paralelo=paralelo,
                periodo=periodo_obj.nombre,
                periodo_id=periodo_obj.id,
                codigo_inscripcion=codigo,
                docente_id=docente_obj.id,
                activo=activo,
                creado_en=_dt(25 if activo else 200, 8, 30),
            )
            db.add(curso)
            db.flush()
            cursos_map[clave] = curso

            for est_idx in indices:
                usuario = ESTUDIANTES_DATA[est_idx][0]
                sid = estudiantes_map[usuario]["student_id"]
                db.add(Matricula(curso_id=curso.id, student_id=sid, fecha=_dt(24 if activo else 195, 9, 0)))
        db.commit()

        # 6. Cuestionarios (1 de ejemplo + 6 de docentes = 7)
        cuestionarios_svc.seed_cuestionario_ejemplo(db)
        cuestionarios_map: Dict[str, Cuestionario] = {}
        for item in CUESTIONARIOS_DATA:
            payload = CuestionarioIn(
                titulo=item["titulo"],
                descripcion=item["descripcion"],
                materia=item["materia"],
                preguntas=[PreguntaCuestionarioIn(**p) for p in item["preguntas"]],
            )
            campos, preguntas_norm = cuestionarios_svc.validar_cuestionario(payload)
            c = Cuestionario(
                docente_id=docentes_map[item["docente"]].id,
                es_ejemplo=False,
                **campos,
            )
            cuestionarios_svc.reemplazar_preguntas(c, preguntas_norm)
            db.add(c)
            db.flush()
            cuestionarios_map[item["clave"]] = c
        db.commit()

        # 7. Partidas terminadas (3) + construir los intentos `juego_en_vivo`
        intentos_por_usuario = _construir_intentos_base()

        for partida in PARTIDAS_DATA:
            docente_obj = docentes_map[partida["docente"]]
            curso_obj = cursos_map[partida["curso_clave"]]
            cuest_obj = cuestionarios_map[partida["cuestionario_clave"]]
            snapshot = cuestionarios_svc.snapshot_preguntas(cuest_obj)
            total_preg = len(snapshot)

            fecha_creado = _dt(partida["dias_atras"], partida["hora"], 0)
            fecha_inicio = fecha_creado + timedelta(minutes=2)
            fecha_fin = fecha_inicio + timedelta(minutes=8)

            sesion = GameSession(
                id=partida["pin"],
                creado_por=docente_obj.username,
                docente_id=docente_obj.id,
                estado="terminado",
                pregunta_actual_index=total_preg - 1,
                cuestionario_id=cuest_obj.id,
                titulo=cuest_obj.titulo,
                materia=cuest_obj.materia,
                preguntas_json=json.dumps(snapshot, ensure_ascii=False),
                tiempo_por_pregunta=partida["tiempo_por_pregunta"],
                permitir_invitados=partida["permitir_invitados"],
                curso_id=curso_obj.id,
                creado_en=fecha_creado,
                iniciado_en=fecha_inicio,
                terminado_en=fecha_fin,
            )
            db.add(sesion)
            db.flush()

            # Precalcular puntajes para posiciones exactas
            calculados = []
            for usuario, apodo, opciones_elegidas, tiempos_ms in partida["participantes"]:
                assert len(opciones_elegidas) == total_preg and len(tiempos_ms) == total_preg
                aciertos = 0
                respuestas_detalle = []
                errores_temas: List[str] = []
                for p_idx, (opt, t_ms) in enumerate(zip(opciones_elegidas, tiempos_ms)):
                    preg = snapshot[p_idx]
                    es_ok = opt is not None and opt == preg["correcta_index"]
                    if es_ok:
                        aciertos += 1
                    else:
                        etiqueta = preg.get("tema") or preg["enunciado"][:60]
                        if etiqueta not in errores_temas:
                            errores_temas.append(etiqueta)
                    respuestas_detalle.append((p_idx, opt, es_ok, t_ms))
                calculados.append({
                    "usuario": usuario,
                    "apodo": apodo,
                    "es_invitado": usuario is None,
                    "student_id": estudiantes_map[usuario]["student_id"] if usuario else None,
                    "aciertos": aciertos,
                    "puntaje": 100 * aciertos,
                    "respuestas": respuestas_detalle,
                    "errores_temas": errores_temas,
                    "tiempos_ms": tiempos_ms,
                })

            for idx_p, entry in enumerate(calculados):
                posicion = 1 + sum(1 for otro in calculados if otro["puntaje"] > entry["puntaje"])
                participacion = ParticipacionJuego(
                    pin=partida["pin"],
                    student_id=entry["student_id"],
                    apodo=entry["apodo"],
                    es_invitado=entry["es_invitado"],
                    puntaje=entry["puntaje"],
                    aciertos=entry["aciertos"],
                    total_preguntas=total_preg,
                    posicion=posicion,
                    unido_en=fecha_creado + timedelta(seconds=10 + idx_p * 5),
                )
                db.add(participacion)
                db.flush()
                for p_idx, opt, es_ok, t_ms in entry["respuestas"]:
                    db.add(RespuestaJuego(
                        participacion_id=participacion.id,
                        pregunta_index=p_idx,
                        opcion_index=opt,
                        correcta=es_ok,
                        tiempo_respuesta_ms=t_ms,
                    ))

                # Encolar intento `juego_en_vivo` espejo de _terminar_partida
                if not entry["es_invitado"]:
                    usuario = entry["usuario"]
                    puntaje_pct = round(100 * entry["aciertos"] / total_preg)
                    tiempo_seg = round(sum(entry["tiempos_ms"]) / len(entry["tiempos_ms"]) / 1000.0, 2)
                    intentos_por_usuario.setdefault(usuario, []).append({
                        "dias": partida["dias_atras"],
                        "hora": partida["hora"],
                        "minuto": 10,
                        "materia": cuest_obj.materia or cuest_obj.titulo or "Juego en vivo",
                        "tema": cuest_obj.titulo,
                        "puntaje": puntaje_pct,
                        "tiempo": tiempo_seg,
                        "errores": entry["errores_temas"] or None,
                        "origen": "juego_en_vivo",
                        "external_event_id": f"juego:{partida['pin']}:{entry['student_id']}",
                    })
        db.commit()

        # 8. Procesar TODOS los intentos en orden cronológico ascendente por el pipeline oficial
        for usuario, lista_intentos in intentos_por_usuario.items():
            est = estudiantes_map[usuario]
            ordenados = sorted(
                lista_intentos,
                key=lambda item: _dt(item["dias"], item.get("hora", 10), item.get("minuto", 30)),
            )
            for idx_i, item in enumerate(ordenados, start=1):
                fecha_intento = _dt(item["dias"], item.get("hora", 10), item.get("minuto", 30))
                req = StudentAttemptRequest(
                    student_id=est["student_id"],
                    nombre=est["nombre_completo"],
                    puntaje=float(item["puntaje"]),
                    tiempo_respuesta=item.get("tiempo"),
                    errores=item.get("errores"),
                    tema=item["tema"],
                    materia=item["materia"],
                    external_event_id=item.get("external_event_id"),
                    fecha=fecha_intento,
                )
                _procesar_intento_con_idempotencia(req, db, origen=item.get("origen"))

        # 9. Sincronizar DailyStreak, StudentProfile.racha_dias, ultima_interaccion y logros de racha
        for usuario, est in estudiantes_map.items():
            sid = est["student_id"]
            perfil = db.query(StudentProfile).filter(StudentProfile.student_id == sid).first()
            ultimo_intento = (
                db.query(AttemptHistory)
                .filter(AttemptHistory.student_id == sid)
                .order_by(AttemptHistory.fecha.desc(), AttemptHistory.id.desc())
                .first()
            )
            if not ultimo_intento:
                perfil.racha_dias = 0
                perfil.puntos_totales = 0
                perfil.nivel_actual = "principiante"
                perfil.ultima_interaccion = _dt(24, 9, 0)
                continue

            perfil.ultima_interaccion = ultimo_intento.fecha
            dias_cons, mejor_racha = RACHAS_OBJETIVO.get(usuario, (1, 1))
            racha = db.query(DailyStreak).filter(DailyStreak.student_id == sid).first()
            if not racha:
                racha = DailyStreak(student_id=sid)
                db.add(racha)
            racha.dias_consecutivos = dias_cons
            racha.mejor_racha = max(dias_cons, mejor_racha)
            racha.ultima_fecha = ultimo_intento.fecha
            racha.fecha_reset = _dt(19, 12, 0) if dias_cons == 0 else None
            perfil.racha_dias = dias_cons

            # Asegurar insignias de racha coherentes con la racha sincronizada
            existentes = {
                a.tipo_insignia
                for a in db.query(Achievement).filter(Achievement.student_id == sid).all()
            }
            for umbral, tipo_badge in ((3, "racha_3_dias"), (7, "racha_7_dias")):
                if racha.mejor_racha >= umbral and tipo_badge not in existentes:
                    db.add(Achievement(
                        student_id=sid,
                        tipo_insignia=tipo_badge,
                        descripcion=DESCRIPCIONES_INSIGNIA[tipo_badge],
                        puntos_premio=15,
                        fecha_desbloqueada=ultimo_intento.fecha,
                    ))
                    perfil.puntos_totales += 15
                    existentes.add(tipo_badge)

        # 10. Palabras prohibidas de moderación (3)
        for palabra in PALABRAS_PROHIBIDAS_DATA:
            db.add(BannedNickname(palabra=palabra, creado_por="admin", creado_en=_dt(20, 9, 0)))

        # 11. Conversación de muestra en AgentMessage para sofia.vargas
        sofia_sid = estudiantes_map["sofia.vargas"]["student_id"]
        conversacion_muestra = [
            (
                "user",
                "Hola, ¿cómo voy en Matemáticas esta semana y qué debería practicar para el examen?",
                _dt(0, 17, 10),
            ),
            (
                "assistant",
                "¡Excelente ritmo, Sofía! Mantienes un nivel avanzado con promedio sobresaliente y una racha de 9 días. "
                "Ya dominas ecuaciones lineales, factorización y ecuaciones cuadráticas; para el examen te sugiero practicar "
                "2 ejercicios integradores de sistemas de ecuaciones con tiempo cronometrado.",
                _dt(0, 17, 10) + timedelta(seconds=12),
            ),
            (
                "user",
                "¿Me puedes dar un consejo rápido para no equivocarme con signos en factorización?",
                _dt(0, 17, 12),
            ),
            (
                "assistant",
                "Antes de cerrar tu respuesta, multiplica mentalmente los dos factores obtenidos y verifica que el término "
                "del medio coincida en signo y valor con el polinomio original. Esa comprobación tarda menos de 10 segundos.",
                _dt(0, 17, 12) + timedelta(seconds=10),
            ),
        ]
        for rol, msg, fecha_msg in conversacion_muestra:
            db.add(AgentMessage(student_id=sofia_sid, rol=rol, mensaje=msg, fecha=fecha_msg))

        db.commit()

        # Conteos exactos
        conteos = {
            "periodos": db.query(PeriodoAcademico).count(),
            "admins": db.query(AccountUser).filter(AccountUser.role == "admin").count(),
            "docentes": db.query(AccountUser).filter(AccountUser.role == "docente").count(),
            "estudiantes": db.query(AccountUser).filter(AccountUser.role == "estudiante").count(),
            "cursos": db.query(Curso).count(),
            "matriculas": db.query(Matricula).count(),
            "cuestionarios": db.query(Cuestionario).count(),
            "intentos": db.query(AttemptHistory).count(),
            "logros": db.query(Achievement).count(),
            "partidas": db.query(GameSession).count(),
            "participaciones_juego": db.query(ParticipacionJuego).count(),
            "respuestas_juego": db.query(RespuestaJuego).count(),
            "palabras_prohibidas": db.query(BannedNickname).count(),
            "mensajes_chat": db.query(AgentMessage).count(),
        }
        return {
            "conteos": conteos,
            "estudiantes_map": estudiantes_map,
            "cursos_map": {k: c.codigo_inscripcion for k, c in cursos_map.items()},
            "cedulas_usadas": cedulas_usadas,
        }
    finally:
        db.close()
        # Volcar WAL al archivo principal students.db para que quede autocontenido
        with engine.connect() as conn:
            conn.exec_driver_sql("PRAGMA wal_checkpoint(TRUNCATE)")
        engine.dispose()


# ============ GENERACIÓN DE LOS 4 ARCHIVOS EN datos_prueba/ ============

def _aplicar_estilo_encabezado(hoja, anchos: Tuple[int, ...]) -> None:
    from openpyxl.styles import Alignment, Font, PatternFill

    relleno = PatternFill("solid", start_color="3D6B52", end_color="3D6B52")
    for celda in hoja[1]:
        celda.font = Font(bold=True, color="FFFFFF")
        celda.fill = relleno
        celda.alignment = Alignment(horizontal="center", vertical="center")
    hoja.freeze_panes = "A2"
    for idx, ancho in enumerate(anchos, start=1):
        letra = chr(ord("A") + idx - 1)
        hoja.column_dimensions[letra].width = ancho


def _generar_archivos_prueba(estudiantes_map: Dict[str, Dict[str, Any]], cedulas_bd: set[str]) -> Dict[str, int]:
    from openpyxl import Workbook

    DATOS_DIR.mkdir(parents=True, exist_ok=True)
    resumen_archivos: Dict[str, int] = {}

    # 1. datos_prueba/importar_notas_matematicas_10A.xlsx (10 filas de Mat 10A)
    filas_mat_10a = [
        ("sofia.vargas", "Matemáticas", "Sistemas de ecuaciones", 98, 40.5, "", "2026-12-15"),
        ("mateo.paredes", "Matemáticas", "Sistemas de ecuaciones", 92, 48.0, "", "2026-12-15"),
        ("camila.torres", "Matemáticas", "Sistemas de ecuaciones", 94, 96.0, "", "2026-12-15"),
        ("diego.zambrano", "Matemáticas", "Sistemas de ecuaciones", 50, 14.0, "Signos, Lectura apresurada", "2026-12-15"),
        ("valentina.cevallos", "Matemáticas", "Sistemas de ecuaciones", 42, 136.0, "Despeje, Planteamiento", "2026-12-15"),
        ("sebastian.ponce", "Matemáticas", "Sistemas de ecuaciones", 46, 128.0, "Despeje, Planteamiento", "2026-12-15"),
        ("luciana.quinonez", "Matemáticas", "Sistemas de ecuaciones", 74, 56.0, "Factorización", "2026-12-15"),
        ("nicolas.maldonado", "Matemáticas", "Sistemas de ecuaciones", 60, 64.0, "Signos", "2026-12-15"),
        ("isabella.castro", "Matemáticas", "Sistemas de ecuaciones", 86, 47.5, "", "2026-12-15"),
        ("emilio.macias", "Matemáticas", "Sistemas de ecuaciones", 72, 58.0, "Despeje", "2026-12-15"),
    ]
    libro_mat = Workbook()
    hoja_mat = libro_mat.active
    hoja_mat.title = "Resultados"
    headers_notas = ["usuario", "cedula", "materia", "tema", "puntaje", "tiempo_respuesta", "errores", "fecha"]
    hoja_mat.append(headers_notas)
    for usuario, materia, tema, puntaje, tiempo, errores, fecha in filas_mat_10a:
        ced = estudiantes_map[usuario]["cedula"]
        assert estudiantes_carga.validar_cedula(ced)
        hoja_mat.append([usuario, ced, materia, tema, puntaje, tiempo, errores, fecha])
        celda_ced = hoja_mat.cell(row=hoja_mat.max_row, column=2)
        celda_ced.number_format = "@"
        celda_ced.data_type = "s"
    _aplicar_estilo_encabezado(hoja_mat, (20, 16, 18, 24, 12, 18, 28, 14))
    ruta_mat = DATOS_DIR / "importar_notas_matematicas_10A.xlsx"
    libro_mat.save(ruta_mat)
    resumen_archivos[str(ruta_mat)] = len(filas_mat_10a)

    # 2. datos_prueba/importar_notas_ciencias_9B.csv (8 filas de Ciencias 9B)
    filas_cie_9b = [
        ("martina.villacis", "Ciencias Naturales", "Energía y movimiento", 97, 42.0, "", "2026-12-15"),
        ("joaquin.jaramillo", "Ciencias Naturales", "Energía y movimiento", 89, 51.0, "", "2026-12-15"),
        ("antonella.carrillo", "Ciencias Naturales", "Energía y movimiento", 52, 13.5, "Lectura apresurada, Unidades físicas", "2026-12-15"),
        ("benjamin.narvaez", "Ciencias Naturales", "Energía y movimiento", 44, 134.0, "Leyes de Newton, Unidades físicas", "2026-12-15"),
        ("emilia.cordova", "Ciencias Naturales", "Energía y movimiento", 76, 55.0, "Energía mecánica", "2026-12-15"),
        ("fernando.vega", "Ciencias Naturales", "Energía y movimiento", 70, 60.0, "Orgánulos celulares", "2026-12-15"),
        ("camila.torres", "Ciencias Naturales", "Energía y movimiento", 93, 98.0, "", "2026-12-15"),
        ("nicolas.maldonado", "Ciencias Naturales", "Energía y movimiento", 62, 66.0, "Unidades físicas", "2026-12-15"),
    ]
    ruta_cie = DATOS_DIR / "importar_notas_ciencias_9B.csv"
    with ruta_cie.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(headers_notas)
        for usuario, materia, tema, puntaje, tiempo, errores, fecha in filas_cie_9b:
            ced = estudiantes_map[usuario]["cedula"]
            assert estudiantes_carga.validar_cedula(ced)
            writer.writerow([usuario, ced, materia, tema, puntaje, tiempo, errores, fecha])
    resumen_archivos[str(ruta_cie)] = len(filas_cie_9b)

    # 3. datos_prueba/importar_estudiantes_nuevos.xlsx (8 nuevos + 1 ya existente de otro curso)
    cedulas_nuevas_xlsx: set[str] = set()
    libro_est = Workbook()
    hoja_est = libro_est.active
    hoja_est.title = "Estudiantes"
    headers_est = ["cedula", "nombres", "apellidos", "correo", "usuario"]
    hoja_est.append(headers_est)

    filas_est_xlsx = []
    for prov, tercer, seq, nombres, apellidos, correo, usuario in NUEVOS_ESTUDIANTES_XLSX:
        ced = generar_cedula_valida(prov, tercer, seq)
        assert ced not in cedulas_bd and ced not in cedulas_nuevas_xlsx
        cedulas_nuevas_xlsx.add(ced)
        filas_est_xlsx.append([ced, nombres, apellidos, correo, usuario])

    # +1 estudiante existente de otro curso (martina.villacis está en Ciencias 9B y Lengua 1BGU A, NO en Mat 10A)
    martina = estudiantes_map["martina.villacis"]
    filas_est_xlsx.append([
        martina["cedula"],
        martina["nombres"],
        martina["apellidos"],
        martina["correo"],
        martina["usuario"],
    ])

    for fila in filas_est_xlsx:
        hoja_est.append(fila)
        celda_ced = hoja_est.cell(row=hoja_est.max_row, column=1)
        celda_ced.number_format = "@"
        celda_ced.data_type = "s"
    _aplicar_estilo_encabezado(hoja_est, (16, 26, 26, 34, 22))
    ruta_est_xlsx = DATOS_DIR / "importar_estudiantes_nuevos.xlsx"
    libro_est.save(ruta_est_xlsx)
    resumen_archivos[str(ruta_est_xlsx)] = len(filas_est_xlsx)

    # 4. datos_prueba/importar_estudiantes_nuevos.csv (5 nuevos adicionales disjuntos)
    cedulas_nuevas_csv: set[str] = set()
    ruta_est_csv = DATOS_DIR / "importar_estudiantes_nuevos.csv"
    with ruta_est_csv.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(headers_est)
        for prov, tercer, seq, nombres, apellidos, correo, usuario in NUEVOS_ESTUDIANTES_CSV:
            ced = generar_cedula_valida(prov, tercer, seq)
            assert ced not in cedulas_bd and ced not in cedulas_nuevas_xlsx and ced not in cedulas_nuevas_csv
            cedulas_nuevas_csv.add(ced)
            writer.writerow([ced, nombres, apellidos, correo, usuario])
    resumen_archivos[str(ruta_est_csv)] = len(NUEVOS_ESTUDIANTES_CSV)

    return resumen_archivos


def main() -> None:
    resultado = _sembrar_bd()
    archivos = _generar_archivos_prueba(resultado["estudiantes_map"], resultado["cedulas_usadas"])

    print("[OK] Base de datos students.db reiniciada y poblada con éxito.")
    print("Conteos sembrados:")
    for clave, valor in resultado["conteos"].items():
        print(f"  - {clave}: {valor}")

    print("\nCódigos de curso:")
    for clave, codigo in resultado["cursos_map"].items():
        print(f"  - {clave}: {codigo}")

    print("\nArchivos de prueba generados en datos_prueba/:")
    for ruta, filas in archivos.items():
        print(f"  - {ruta} ({filas} filas)")


if __name__ == "__main__":
    main()

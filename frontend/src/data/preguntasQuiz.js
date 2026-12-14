// Banco de preguntas para el mini-quiz jugable de Integraciones (Kahoot/Quizizz).
// Los nombres de `materia`/`tema` se mantienen coherentes con MATERIAS/ERRORES_SUGERIDOS
// de EstudianteTab.jsx para que los resultados combinen con el resto del prototipo.
export const PREGUNTAS_QUIZ = [
  {
    materia: 'Matemáticas',
    tema: 'Ecuaciones lineales',
    pregunta: '¿Cuál es el valor de x en 2x + 4 = 10?',
    opciones: ['x = 2', 'x = 3', 'x = 4', 'x = 6'],
    correcta: 1,
  },
  {
    materia: 'Ciencias Naturales',
    tema: 'Sistema digestivo',
    pregunta: '¿Qué órgano produce la bilis para digerir las grasas?',
    opciones: ['Hígado', 'Riñón', 'Páncreas', 'Bazo'],
    correcta: 0,
  },
  {
    materia: 'Lengua y Literatura',
    tema: 'Comprensión lectora',
    pregunta: '¿Cómo se llama la idea principal que resume el contenido de un texto?',
    opciones: ['Tesis', 'Rima', 'Metáfora', 'Prólogo'],
    correcta: 0,
  },
  {
    materia: 'Programación',
    tema: 'Estructuras de control',
    pregunta: '¿Qué palabra clave de JavaScript repite un bloque mientras se cumple una condición?',
    opciones: ['if', 'while', 'switch', 'catch'],
    correcta: 1,
  },
  {
    materia: 'Base de Datos',
    tema: 'SQL JOIN',
    pregunta: '¿Qué cláusula SQL combina filas de dos tablas según una condición en común?',
    opciones: ['WHERE', 'JOIN', 'GROUP BY', 'ORDER BY'],
    correcta: 1,
  },
  {
    materia: 'Matemáticas',
    tema: 'Razonamiento lógico',
    pregunta: 'Si todos los perros ladran y Rex es un perro, ¿qué se puede concluir?',
    opciones: ['Rex ladra', 'Rex maúlla', 'Rex vuela', 'No se puede saber'],
    correcta: 0,
  },
]

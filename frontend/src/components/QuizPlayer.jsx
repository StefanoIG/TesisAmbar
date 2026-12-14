import { useEffect, useRef, useState } from 'react'
import { CheckCircle2, XCircle } from 'lucide-react'

const TIEMPO_FEEDBACK_MS = 1000

export default function QuizPlayer({ preguntas, onTerminar }) {
  const [iniciado, setIniciado] = useState(false)
  const [jugado, setJugado] = useState(false)
  const [indice, setIndice] = useState(0)
  const [seleccion, setSeleccion] = useState(null)
  const [correctas, setCorrectas] = useState(0)
  const [erroresAcumulados, setErroresAcumulados] = useState([])
  const inicioMsRef = useRef(null)
  const timeoutRef = useRef(null)

  useEffect(() => {
    return () => {
      if (timeoutRef.current) clearTimeout(timeoutRef.current)
    }
  }, [])

  function empezar() {
    inicioMsRef.current = Date.now()
    setIndice(0)
    setSeleccion(null)
    setCorrectas(0)
    setErroresAcumulados([])
    setIniciado(true)
  }

  function responder(opcionIndex) {
    if (seleccion !== null) return // ya respondió esta pregunta

    const pregunta = preguntas[indice]
    const acerto = opcionIndex === pregunta.correcta
    setSeleccion(opcionIndex)

    const nuevasCorrectas = correctas + (acerto ? 1 : 0)
    const nuevosErrores = acerto ? erroresAcumulados : [...erroresAcumulados, pregunta.tema]
    setCorrectas(nuevasCorrectas)
    setErroresAcumulados(nuevosErrores)

    timeoutRef.current = setTimeout(() => {
      const esUltima = indice === preguntas.length - 1
      if (esUltima) {
        const total = preguntas.length
        const correctAnswers = nuevasCorrectas
        const incorrectAnswers = total - nuevasCorrectas
        const errors = [...new Set(nuevosErrores)]
        const timeSpent = Math.round((Date.now() - inicioMsRef.current) / 1000)
        const score = Math.round((correctAnswers / total) * 100)

        setIniciado(false)
        setJugado(true)
        onTerminar({
          score,
          correct_answers: correctAnswers,
          incorrect_answers: incorrectAnswers,
          time_spent: timeSpent,
          errors,
          ultimaMateria: pregunta.materia,
          ultimoTema: pregunta.tema,
        })
      } else {
        setIndice(indice + 1)
        setSeleccion(null)
      }
    }, TIEMPO_FEEDBACK_MS)
  }

  if (!iniciado) {
    return (
      <div className="flex flex-col items-center gap-3 py-6 text-center">
        <p className="text-sm text-stone-500">
          {jugado
            ? 'Resultado enviado. Podés jugar de nuevo para probar otro resultado.'
            : `Jugá un mini-quiz de ${preguntas.length} preguntas. El resultado se calcula con lo que respondas y se envía automáticamente al webhook.`}
        </p>
        <button
          onClick={empezar}
          className="bg-brand-700 hover:bg-brand-800 text-white rounded-lg py-2.5 px-6 text-sm font-semibold transition-colors"
        >
          {jugado ? 'Volver a jugar' : 'Empezar quiz'}
        </button>
      </div>
    )
  }

  const pregunta = preguntas[indice]

  return (
    <div className="flex flex-col gap-3">
      <p className="text-xs font-medium text-stone-500">
        Pregunta {indice + 1} de {preguntas.length} · {pregunta.materia}
      </p>
      <p className="font-semibold text-stone-800">{pregunta.pregunta}</p>
      <div className="flex flex-col gap-2">
        {pregunta.opciones.map((opcion, opcionIndex) => {
          const esSeleccionada = seleccion === opcionIndex
          const esCorrecta = opcionIndex === pregunta.correcta
          let estilo = 'border-stone-200 hover:border-brand-400'
          if (seleccion !== null) {
            if (esCorrecta) estilo = 'border-green-500 bg-green-50'
            else if (esSeleccionada) estilo = 'border-red-500 bg-red-50'
          }

          return (
            <button
              key={opcionIndex}
              onClick={() => responder(opcionIndex)}
              disabled={seleccion !== null}
              className={`flex items-center justify-between gap-2 border-2 rounded-lg px-3 py-2.5 text-sm text-left transition-colors disabled:cursor-default ${estilo}`}
            >
              <span>{opcion}</span>
              {seleccion !== null && esCorrecta && <CheckCircle2 size={16} className="text-green-600 shrink-0" />}
              {seleccion !== null && esSeleccionada && !esCorrecta && <XCircle size={16} className="text-red-500 shrink-0" />}
            </button>
          )
        })}
      </div>
    </div>
  )
}

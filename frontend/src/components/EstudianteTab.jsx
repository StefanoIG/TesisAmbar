import { useEffect, useState } from 'react'
import { Trophy, Lightbulb, BarChart3, Send, Eraser } from 'lucide-react'
import { API_BASE } from '../api.js'

const MATERIAS = [
  'Matemáticas',
  'Lengua y Literatura',
  'Ciencias Naturales',
  'Estudios Sociales',
  'Inglés',
  'Programación',
  'Base de Datos',
  'Otro',
]

const ERRORES_SUGERIDOS = ['Ecuaciones lineales', 'Comprensión lectora', 'Ortografía', 'Razonamiento lógico', 'SQL JOIN']

export default function EstudianteTab({ studentId, setStudentId, nombre, setNombre }) {
  const [score, setScore] = useState('')
  const [tiempo, setTiempo] = useState('')
  const [materia, setMateria] = useState(MATERIAS[0])
  const [temaEspecifico, setTemaEspecifico] = useState('')
  const [erroresSeleccionados, setErroresSeleccionados] = useState([])
  const [erroresCustom, setErroresCustom] = useState('')
  const [enviando, setEnviando] = useState(false)
  const [feedback, setFeedback] = useState(null)
  const [feedbackError, setFeedbackError] = useState('')
  const [progreso, setProgreso] = useState({ puntos: 0, racha: 0, nivel: 'principiante', promedio: '--' })

  useEffect(() => {
    actualizarEstadisticas(studentId || 'A01')
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  async function actualizarEstadisticas(id) {
    try {
      const response = await fetch(`${API_BASE}/estudiante/historial?student_id=${encodeURIComponent(id)}`)
      if (!response.ok) {
        // 404 u otro error: no actualizamos nada, nunca mostramos "undefined".
        return
      }
      const data = await response.json()
      setProgreso({
        puntos: data.puntos_totales,
        racha: data.racha_dias,
        nivel: data.nivel_actual,
        promedio: data.promedio_puntaje != null ? data.promedio_puntaje.toFixed(1) : '--',
      })
    } catch {
      // Silencioso: igual que el comportamiento original.
    }
  }

  function toggleError(error) {
    setErroresSeleccionados((prev) =>
      prev.includes(error) ? prev.filter((item) => item !== error) : [...prev, error]
    )
  }

  function temaFinal() {
    const extra = temaEspecifico.trim()
    return extra ? `${materia} - ${extra}` : materia
  }

  function limpiar() {
    setScore('')
    setTiempo('')
    setTemaEspecifico('')
    setErroresCustom('')
    setErroresSeleccionados([])
    setMateria(MATERIAS[0])
  }

  async function enviar(event) {
    event.preventDefault()
    if (!score) {
      setFeedbackError('Ingresa un puntaje válido.')
      return
    }

    const id = studentId.trim() || 'A01'
    let errores = [...erroresSeleccionados]
    if (erroresCustom) {
      errores = errores.concat(
        erroresCustom
          .split(',')
          .map((item) => item.trim())
          .filter(Boolean)
      )
    }

    setEnviando(true)
    setFeedback(null)
    setFeedbackError('')

    try {
      const response = await fetch(`${API_BASE}/estudiante/intento`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          student_id: id,
          nombre: nombre.trim() || null,
          puntaje: parseFloat(score),
          tiempo_respuesta: tiempo ? parseFloat(tiempo) : null,
          errores: errores.length > 0 ? errores : null,
          tema: temaFinal() || null,
        }),
      })

      if (!response.ok) {
        throw new Error(`Error: ${response.status}`)
      }

      const data = await response.json()
      setFeedback(data)
      await actualizarEstadisticas(id)
      limpiar()
    } catch (error) {
      setFeedbackError(error.message)
    } finally {
      setEnviando(false)
    }
  }

  return (
    <div className="bg-white rounded-2xl shadow-sm border border-slate-200 p-6 flex flex-col gap-4">
      <h3 className="text-lg font-semibold text-slate-800">Registra tu intento</h3>

      <form onSubmit={enviar} className="flex flex-col gap-4">
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <Field label="ID estudiante">
            <input
              type="text"
              value={studentId}
              onChange={(event) => setStudentId(event.target.value)}
              placeholder="Ej: A01"
              className="border-2 border-slate-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-brand-500"
            />
          </Field>
          <Field label="Nombre (opcional)">
            <input
              type="text"
              value={nombre}
              onChange={(event) => setNombre(event.target.value)}
              placeholder="Tu nombre"
              className="border-2 border-slate-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-brand-500"
            />
          </Field>
          <Field label="Puntaje">
            <input
              type="number"
              min="0"
              max="100"
              required
              value={score}
              onChange={(event) => setScore(event.target.value)}
              placeholder="0-100"
              className="border-2 border-slate-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-brand-500"
            />
          </Field>
          <Field label="Tiempo de respuesta (segundos)">
            <input
              type="number"
              min="0"
              step="0.1"
              value={tiempo}
              onChange={(event) => setTiempo(event.target.value)}
              placeholder="Ej: 180"
              className="border-2 border-slate-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-brand-500"
            />
          </Field>
        </div>

        <Field label="Tema evaluado">
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
            {MATERIAS.map((item) => (
              <button
                type="button"
                key={item}
                onClick={() => setMateria(item)}
                className={`rounded-lg px-2.5 py-2 text-xs text-center transition-colors border ${
                  materia === item
                    ? 'bg-brand-700 text-white border-brand-700'
                    : 'bg-brand-50 text-brand-700 border-brand-200 hover:bg-brand-100'
                }`}
              >
                {item}
              </button>
            ))}
          </div>
          <input
            type="text"
            value={temaEspecifico}
            onChange={(event) => setTemaEspecifico(event.target.value)}
            placeholder="Ej: ecuaciones lineales, comprensión lectora, célula"
            className="mt-2 border-2 border-slate-200 rounded-lg px-3 py-2 text-sm w-full focus:outline-none focus:border-brand-500"
          />
        </Field>

        <Field label="Errores encontrados">
          <div className="flex flex-wrap gap-2">
            {ERRORES_SUGERIDOS.map((error) => (
              <button
                type="button"
                key={error}
                onClick={() => toggleError(error)}
                className={`rounded-full px-3 py-1.5 text-xs transition-colors ${
                  erroresSeleccionados.includes(error)
                    ? 'bg-green-600 text-white'
                    : 'bg-brand-600 text-white hover:bg-brand-700'
                }`}
              >
                {error}
              </button>
            ))}
          </div>
          <textarea
            value={erroresCustom}
            onChange={(event) => setErroresCustom(event.target.value)}
            placeholder="O escribe errores personalizados (separados por comas)"
            className="mt-2 border-2 border-slate-200 rounded-lg px-3 py-2 text-sm w-full min-h-16 resize-y focus:outline-none focus:border-brand-500"
          />
        </Field>

        <div className="flex gap-2.5">
          <button
            type="submit"
            disabled={enviando}
            className="flex-1 flex items-center justify-center gap-1.5 bg-brand-700 hover:bg-brand-800 text-white rounded-lg py-2.5 text-sm font-semibold transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
          >
            <Send size={15} />
            Enviar intento
          </button>
          <button
            type="button"
            onClick={limpiar}
            className="flex-1 flex items-center justify-center gap-1.5 bg-slate-100 hover:bg-slate-200 text-slate-700 rounded-lg py-2.5 text-sm font-semibold"
          >
            <Eraser size={15} />
            Limpiar
          </button>
        </div>
      </form>

      {feedbackError && <p className="text-red-600 text-sm">{feedbackError}</p>}

      {feedback && (
        <div className="flex flex-col gap-2">
          <div className="bg-green-50 border-l-4 border-green-500 rounded-lg px-4 py-2.5 text-sm text-slate-800">
            {feedback.mensaje}
            {feedback.puntos_obtenidos ? (
              <span className="ml-2 inline-block bg-green-600 text-white rounded-full px-2 py-0.5 text-xs">
                +{feedback.puntos_obtenidos} pts
              </span>
            ) : null}
            <span className="ml-2 text-xs text-slate-500">(fuente: {feedback.fuente || 'desconocida'})</span>
          </div>
          <div className="bg-slate-100 rounded-lg px-4 py-2.5 text-sm text-slate-800 flex items-start gap-2">
            <Lightbulb size={16} className="text-amber-500 shrink-0 mt-0.5" />
            {feedback.recomendacion}
          </div>
          {feedback.insignias_desbloqueadas && feedback.insignias_desbloqueadas.length > 0 && (
            <div className="bg-amber-50 border-l-4 border-amber-500 rounded-lg px-4 py-2.5 text-sm font-semibold text-slate-800 flex items-start gap-2">
              <Trophy size={16} className="text-amber-500 shrink-0 mt-0.5" />
              ¡Desbloqueaste: {feedback.insignias_desbloqueadas.join(', ')}!
            </div>
          )}
        </div>
      )}

      <div className="bg-slate-50 rounded-xl p-4 mt-2">
        <h4 className="font-semibold text-slate-800 mb-3 flex items-center gap-2">
          <BarChart3 size={18} className="text-brand-700" />
          Tu progreso
        </h4>
        <Stat label="Puntos totales" value={progreso.puntos} />
        <Stat label="Racha" value={`${progreso.racha} días`} />
        <Stat label="Nivel" value={progreso.nivel} />
        <Stat label="Promedio" value={progreso.promedio} last />
      </div>
    </div>
  )
}

function Field({ label, children }) {
  return (
    <div className="flex flex-col gap-1.5">
      <label className="text-sm font-semibold text-slate-700">{label}</label>
      {children}
    </div>
  )
}

function Stat({ label, value, last }) {
  return (
    <div className={`flex justify-between py-2 ${last ? '' : 'border-b border-slate-200'}`}>
      <span className="font-semibold text-slate-500 text-sm">{label}:</span>
      <span className="font-bold text-brand-700 text-sm">{value}</span>
    </div>
  )
}

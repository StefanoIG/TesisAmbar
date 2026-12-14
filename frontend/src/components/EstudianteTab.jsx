import { useState } from 'react'
import { Trophy, Lightbulb, Send, Eraser } from 'lucide-react'
import { API_BASE, fetchConSesion, mensajeDeError } from '../api.js'
import ProgresoPanel from './ProgresoPanel.jsx'
import { Badge, Button, Card, Chip, Field, Input, Notice, Textarea } from './ui'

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

export default function EstudianteTab({ sesion, onSesionExpirada }) {
  const [score, setScore] = useState('')
  const [tiempo, setTiempo] = useState('')
  const [materia, setMateria] = useState(MATERIAS[0])
  const [temaEspecifico, setTemaEspecifico] = useState('')
  const [erroresSeleccionados, setErroresSeleccionados] = useState([])
  const [erroresCustom, setErroresCustom] = useState('')
  const [enviando, setEnviando] = useState(false)
  const [feedback, setFeedback] = useState(null)
  const [feedbackError, setFeedbackError] = useState('')
  const [recarga, setRecarga] = useState(0)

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
      const response = await fetchConSesion(
        `${API_BASE}/estudiante/intento`,
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            puntaje: parseFloat(score),
            tiempo_respuesta: tiempo ? parseFloat(tiempo) : null,
            errores: errores.length > 0 ? errores : null,
            tema: temaFinal() || null,
            materia,
          }),
        },
        sesion.token,
        onSesionExpirada
      )

      if (!response.ok) throw new Error(await mensajeDeError(response))

      setFeedback(await response.json())
      setRecarga((n) => n + 1)
      limpiar()
    } catch (error) {
      setFeedbackError(error.message)
    } finally {
      setEnviando(false)
    }
  }

  return (
    <div className="flex flex-col gap-8">
      <section className="flex flex-col gap-3">
        <h2 className="text-base font-semibold text-ink">Tu progreso</h2>
        <ProgresoPanel sesion={sesion} onSesionExpirada={onSesionExpirada} recarga={recarga} />
      </section>

      <Card
        title="Registra un intento manual"
        description="Los juegos en vivo se guardan solos en tu progreso. Usa este formulario para sumar el resultado de otra actividad y recibir retroalimentación."
      >
        <form onSubmit={enviar} className="flex flex-col gap-5">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <Field label="Puntaje">
              <Input
                type="number"
                min="0"
                max="100"
                required
                value={score}
                onChange={(event) => setScore(event.target.value)}
                placeholder="0-100"
              />
            </Field>
            <Field label="Tiempo de respuesta (segundos)">
              <Input
                type="number"
                min="0"
                step="0.1"
                value={tiempo}
                onChange={(event) => setTiempo(event.target.value)}
                placeholder="Ej: 180"
              />
            </Field>
          </div>

          <Field label="Tema evaluado">
            <div className="flex flex-col gap-2">
              <div className="flex flex-wrap gap-2">
                {MATERIAS.map((item) => (
                  <Chip key={item} active={materia === item} onClick={() => setMateria(item)}>
                    {item}
                  </Chip>
                ))}
              </div>
              <Input
                type="text"
                aria-label="Tema específico"
                value={temaEspecifico}
                onChange={(event) => setTemaEspecifico(event.target.value)}
                placeholder="Ej: ecuaciones lineales, comprensión lectora, célula"
              />
            </div>
          </Field>

          <Field label="Errores encontrados">
            <div className="flex flex-col gap-2">
              <div className="flex flex-wrap gap-2">
                {ERRORES_SUGERIDOS.map((error) => (
                  <Chip key={error} active={erroresSeleccionados.includes(error)} onClick={() => toggleError(error)}>
                    {error}
                  </Chip>
                ))}
              </div>
              <Textarea
                aria-label="Errores personalizados"
                value={erroresCustom}
                onChange={(event) => setErroresCustom(event.target.value)}
                placeholder="O escribe errores personalizados (separados por comas)"
                className="min-h-16"
              />
            </div>
          </Field>

          <div className="flex gap-2.5">
            <Button type="submit" size="lg" disabled={enviando} className="flex-1">
              <Send size={15} />
              Enviar intento
            </Button>
            <Button variant="secondary" size="lg" onClick={limpiar} className="flex-1">
              <Eraser size={15} />
              Limpiar
            </Button>
          </div>
        </form>

        {feedbackError && <Notice tone="danger">{feedbackError}</Notice>}

        {feedback && (
          <div className="flex flex-col gap-2.5">
            <Notice tone="success">
              {feedback.mensaje}
              {feedback.puntos_obtenidos ? (
                <Badge tone="moss" className="ml-2 tnum">
                  +{feedback.puntos_obtenidos} pts
                </Badge>
              ) : null}
              <span className="ml-2 text-xs text-ink-muted">(fuente: {feedback.fuente || 'desconocida'})</span>
            </Notice>
            <Notice tone="info" icon={Lightbulb}>
              {feedback.recomendacion}
            </Notice>
            {feedback.insignias_desbloqueadas && feedback.insignias_desbloqueadas.length > 0 && (
              <Notice tone="warning" icon={Trophy}>
                <span className="font-medium">Desbloqueaste: {feedback.insignias_desbloqueadas.join(', ')}</span>
              </Notice>
            )}
          </div>
        )}
      </Card>
    </div>
  )
}

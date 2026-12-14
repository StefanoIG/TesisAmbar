import { useState } from 'react'
import { Eraser, Lightbulb, Send, Trophy } from 'lucide-react'
import { API_BASE, fetchConSesion, mensajeDeError } from '../api.js'
import { MATERIAS_COMUNES, etiquetaInsignia } from '../formatters.js'
import ProgresoPanel from './ProgresoPanel.jsx'
import { Badge, Button, Card, Chip, Field, FormFooter, Input, Notice, Select, Textarea } from './ui'

const ERRORES_SUGERIDOS = ['Ecuaciones lineales', 'Comprensión lectora', 'Ortografía', 'Razonamiento lógico', 'SQL JOIN']

export default function EstudianteTab({ sesion, onSesionExpirada }) {
  const [score, setScore] = useState('')
  const [tiempo, setTiempo] = useState('')
  const [materia, setMateria] = useState(MATERIAS_COMUNES[0])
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

  function limpiarCampos() {
    setScore('')
    setTiempo('')
    setTemaEspecifico('')
    setErroresCustom('')
    setErroresSeleccionados([])
    setMateria(MATERIAS_COMUNES[0])
  }

  function limpiar() {
    limpiarCampos()
    setFeedback(null)
    setFeedbackError('')
  }

  async function enviar(event) {
    event.preventDefault()
    const puntajeNum = Number(score)
    if (score === '' || !Number.isFinite(puntajeNum) || puntajeNum < 0 || puntajeNum > 100) {
      setFeedbackError('Ingresa un puntaje válido entre 0 y 100.')
      return
    }
    if (tiempo !== '' && (!Number.isFinite(Number(tiempo)) || Number(tiempo) < 0)) {
      setFeedbackError('El tiempo de respuesta debe ser un número positivo.')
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
            puntaje: puntajeNum,
            tiempo_respuesta: tiempo !== '' ? parseFloat(tiempo) : null,
            errores: errores.length > 0 ? errores : null,
            tema: temaFinal() || null,
            materia,
          }),
        },
        sesion.token,
        onSesionExpirada
      )

      if (!response.ok) throw new Error(await mensajeDeError(response, 'No se pudo registrar el intento.'))

      setFeedback(await response.json())
      setRecarga((n) => n + 1)
      limpiarCampos()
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
        className="max-w-3xl"
        title="Registrar intento manual"
        description="Los juegos en vivo se guardan solos en tu progreso. Usa este formulario para sumar el resultado de otra actividad y recibir retroalimentación."
      >
        <form onSubmit={enviar} noValidate className="flex flex-col gap-5">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <Field label="Materia">
              <Select value={materia} disabled={enviando} onChange={(event) => setMateria(event.target.value)}>
                {MATERIAS_COMUNES.map((item) => (
                  <option key={item} value={item}>
                    {item}
                  </option>
                ))}
              </Select>
            </Field>
            <Field label="Tema específico (opcional)">
              <Input
                type="text"
                disabled={enviando}
                value={temaEspecifico}
                onChange={(event) => setTemaEspecifico(event.target.value)}
                placeholder="Ej. ecuaciones lineales, SQL JOIN, célula"
              />
            </Field>
            <Field label="Puntaje (0 a 100)">
              <Input
                type="number"
                min="0"
                max="100"
                required
                disabled={enviando}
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
                disabled={enviando}
                value={tiempo}
                onChange={(event) => setTiempo(event.target.value)}
                placeholder="Ej. 180"
              />
            </Field>
          </div>

          <Field label="Errores encontrados (opcional)">
            <div className="flex flex-col gap-2.5">
              <div className="flex flex-wrap gap-2">
                {ERRORES_SUGERIDOS.map((error) => (
                  <Chip
                    key={error}
                    active={erroresSeleccionados.includes(error)}
                    disabled={enviando}
                    onClick={() => toggleError(error)}
                  >
                    {error}
                  </Chip>
                ))}
              </div>
              <Textarea
                aria-label="Errores personalizados"
                disabled={enviando}
                value={erroresCustom}
                onChange={(event) => setErroresCustom(event.target.value)}
                placeholder="O escribe errores personalizados (separados por comas)"
                className="min-h-16"
              />
            </div>
          </Field>

          {feedbackError && <Notice tone="danger">{feedbackError}</Notice>}

          <FormFooter>
            <Button variant="secondary" onClick={limpiar} disabled={enviando}>
              <Eraser size={15} />
              Limpiar
            </Button>
            <Button type="submit" disabled={enviando}>
              <Send size={15} />
              {enviando ? 'Registrando...' : 'Registrar intento'}
            </Button>
          </FormFooter>
        </form>

        {feedback && (
          <div className="flex flex-col gap-2.5 pt-2 border-t border-line">
            <Notice tone="success">
              <span>{feedback.mensaje}</span>
              {feedback.puntos_obtenidos ? (
                <Badge tone="moss" className="ml-2 tnum">
                  +{feedback.puntos_obtenidos} pts
                </Badge>
              ) : null}
            </Notice>
            <Notice tone="info" icon={Lightbulb}>
              {feedback.recomendacion}
            </Notice>
            {feedback.insignias_desbloqueadas && feedback.insignias_desbloqueadas.length > 0 && (
              <Notice tone="warning" icon={Trophy}>
                <div className="flex flex-wrap items-center gap-1.5">
                  <span className="font-medium">Insignias desbloqueadas:</span>
                  {feedback.insignias_desbloqueadas.map((slug) => (
                    <Badge key={slug} tone="warning">
                      {etiquetaInsignia(slug)}
                    </Badge>
                  ))}
                </div>
              </Notice>
            )}
          </div>
        )}
      </Card>
    </div>
  )
}

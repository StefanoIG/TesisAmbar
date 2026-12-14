import { useRef, useState } from 'react'
import { Gamepad2, Puzzle, Upload, Download, CheckCircle2, XCircle, Lightbulb } from 'lucide-react'
import { API_BASE, fetchConSesion } from '../api.js'
import SubNav from './SubNav.jsx'
import InfoTooltip from './InfoTooltip.jsx'
import QuizPlayer from './QuizPlayer.jsx'
import { PREGUNTAS_QUIZ } from '../data/preguntasQuiz.js'

const SECCIONES = [
  { id: 'kahoot', label: 'Kahoot', icon: Gamepad2 },
  { id: 'quizizz', label: 'Quizizz', icon: Puzzle },
  { id: 'carga-masiva', label: 'Carga masiva', icon: Upload },
]

function parseErrorsFromText(texto) {
  if (!texto) return []
  return texto
    .split(',')
    .map((item) => item.trim())
    .filter(Boolean)
}

export default function IntegracionesTab({ studentId, nombre, sesion, onSesionExpirada }) {
  const [token, setToken] = useState('')
  const [seccionActiva, setSeccionActiva] = useState('kahoot')

  return (
    <div className="bg-white rounded-xl shadow-sm border border-stone-200 p-6 flex flex-col gap-5">
      <p className="text-sm text-stone-500">
        Kahoot y Quizizz envían los resultados de cada quiz a su propio webhook. Pegá el token de
        integración de la plataforma y probá la conexión enviando un resultado.
      </p>

      <SubNav secciones={SECCIONES} activa={seccionActiva} onChange={setSeccionActiva} />

      {seccionActiva !== 'carga-masiva' && (
        <div className="flex flex-col gap-1.5">
          <div className="flex items-center gap-1.5">
            <label className="text-sm font-semibold text-stone-700">Token de integración</label>
            <InfoTooltip texto="Es un token que genera un administrador desde el Panel Admin → Tokens de integración. Tiene fecha de expiración y puede revocarse en cualquier momento." />
          </div>
          <input
            type="password"
            autoComplete="off"
            value={token}
            onChange={(event) => setToken(event.target.value)}
            placeholder="Token de la plataforma"
            className="border-2 border-stone-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-brand-500 max-w-md"
          />
        </div>
      )}

      {seccionActiva === 'kahoot' && (
        <div className="max-w-xl">
          <KahootCard studentId={studentId} nombre={nombre} token={token} />
        </div>
      )}

      {seccionActiva === 'quizizz' && (
        <div className="max-w-xl">
          <QuizizzCard studentId={studentId} nombre={nombre} token={token} />
        </div>
      )}

      {seccionActiva === 'carga-masiva' && (
        sesion ? (
          <CargaArchivoCard sesion={sesion} onSesionExpirada={onSesionExpirada} />
        ) : (
          <p className="text-sm text-stone-500">Necesitás iniciar sesión para usar la carga masiva.</p>
        )
      )}
    </div>
  )
}

function Campo({ label, children }) {
  return (
    <label className="flex flex-col gap-1">
      <span className="text-xs font-medium text-stone-500">{label}</span>
      {children}
    </label>
  )
}

function ResultadoIntegracion({ estado, resultado }) {
  if (estado === 'idle') {
    return <p className="text-sm text-stone-400 min-h-14 flex items-center">Sin resultados todavía.</p>
  }

  if (estado === 'cargando') {
    return (
      <div className="min-h-14 flex items-center gap-2 text-sm text-stone-500">
        <div className="w-4 h-4 border-2 border-stone-200 border-t-brand-500 rounded-full animate-spin" />
        Enviando...
      </div>
    )
  }

  if (estado === 'error') {
    return (
      <div className="min-h-14 flex items-start gap-2 bg-red-50 border-l-4 border-red-500 rounded-lg p-3 text-sm text-stone-800">
        <XCircle size={16} className="text-red-500 shrink-0 mt-0.5" />
        {resultado}
      </div>
    )
  }

  return (
    <div className="min-h-14 flex flex-col gap-2 bg-green-50 border-l-4 border-green-500 rounded-lg p-3 text-sm text-stone-800">
      <div className="flex items-start gap-2">
        <CheckCircle2 size={16} className="text-green-600 shrink-0 mt-0.5" />
        <span>{resultado.mensaje}</span>
      </div>
      <div className="flex items-start gap-2 text-stone-600">
        <Lightbulb size={14} className="text-amber-500 shrink-0 mt-0.5" />
        <span>{resultado.recomendacion}</span>
      </div>
      <p className="text-xs text-stone-500">
        {resultado.materia || 'N/A'} {resultado.tema ? `· ${resultado.tema}` : ''}
      </p>
    </div>
  )
}

function KahootCard({ studentId, nombre, token }) {
  const [score, setScore] = useState('80')
  const [tiempo, setTiempo] = useState('95')
  const [correctas, setCorrectas] = useState('8')
  const [incorrectas, setIncorrectas] = useState('2')
  const [errores, setErrores] = useState('signos, operaciones')
  const [estado, setEstado] = useState('idle')
  const [resultado, setResultado] = useState(null)

  async function enviarWebhook(cuerpoEnviado) {
    setEstado('cargando')
    try {
      const response = await fetch(`${API_BASE}/integraciones/kahoot/webhook`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-Role-Token': token },
        body: JSON.stringify(cuerpoEnviado),
      })
      if (!response.ok) throw new Error(response.status === 401 ? 'Token de integración inválido.' : `Error: ${response.status}`)
      const data = await response.json()
      setResultado(data)
      setEstado('ok')
    } catch (error) {
      setResultado(error.message)
      setEstado('error')
    }
  }

  function onTerminarQuiz(resultadoQuiz) {
    const id = studentId.trim() || 'A01'
    enviarWebhook({
      student_id: id,
      nombre: nombre.trim() || null,
      score: resultadoQuiz.score,
      materia: resultadoQuiz.ultimaMateria || 'Matemáticas',
      tema: resultadoQuiz.ultimoTema || 'Simulación de quiz',
      correct_answers: resultadoQuiz.correct_answers,
      incorrect_answers: resultadoQuiz.incorrect_answers,
      time_spent: resultadoQuiz.time_spent,
      errors: resultadoQuiz.errors,
    })
  }

  function probarManual() {
    const id = studentId.trim() || 'A01'
    enviarWebhook({
      student_id: id,
      nombre: nombre.trim() || null,
      score: parseFloat(score || '80'),
      materia: 'Matemáticas',
      tema: 'Matemáticas',
      correct_answers: parseInt(correctas || '0', 10),
      incorrect_answers: parseInt(incorrectas || '0', 10),
      time_spent: parseFloat(tiempo || '95'),
      errors: parseErrorsFromText(errores),
    })
  }

  return (
    <div className="bg-white border border-stone-200 rounded-xl p-3.5 flex flex-col gap-2.5">
      <h5 className="flex items-center gap-2 font-semibold text-stone-800">
        <Gamepad2 size={17} className="text-brand-600" />
        Kahoot
      </h5>

      <QuizPlayer preguntas={PREGUNTAS_QUIZ} onTerminar={onTerminarQuiz} />

      <ResultadoIntegracion estado={estado} resultado={resultado} />

      <details className="border-t border-stone-200 pt-2.5">
        <summary className="text-xs font-medium text-stone-500 cursor-pointer select-none">
          Modo avanzado: forzar valores manualmente
        </summary>
        <div className="flex flex-col gap-2.5 mt-2.5">
          <div className="grid grid-cols-2 gap-2">
            <Campo label="Puntaje (0-100)">
              <input type="number" min="0" max="100" value={score} onChange={(e) => setScore(e.target.value)} className="border border-stone-200 rounded-lg px-2.5 py-2 text-sm" />
            </Campo>
            <Campo label="Tiempo (segundos)">
              <input type="number" min="0" value={tiempo} onChange={(e) => setTiempo(e.target.value)} className="border border-stone-200 rounded-lg px-2.5 py-2 text-sm" />
            </Campo>
            <Campo label="Respuestas correctas">
              <input type="number" min="0" value={correctas} onChange={(e) => setCorrectas(e.target.value)} className="border border-stone-200 rounded-lg px-2.5 py-2 text-sm" />
            </Campo>
            <Campo label="Respuestas incorrectas">
              <input type="number" min="0" value={incorrectas} onChange={(e) => setIncorrectas(e.target.value)} className="border border-stone-200 rounded-lg px-2.5 py-2 text-sm" />
            </Campo>
            <div className="col-span-2">
              <Campo label="Errores detectados (separados por coma)">
                <textarea value={errores} onChange={(e) => setErrores(e.target.value)} className="w-full border border-stone-200 rounded-lg px-2.5 py-2 text-sm min-h-14 resize-y" />
              </Campo>
            </div>
          </div>
          <button onClick={probarManual} className="bg-stone-100 hover:bg-stone-200 text-stone-700 rounded-lg py-2.5 text-sm font-semibold transition-colors">
            Probar conexión con Kahoot
          </button>
        </div>
      </details>
    </div>
  )
}

function QuizizzCard({ studentId, nombre, token }) {
  const [quizId, setQuizId] = useState('quiz_456')
  const [score, setScore] = useState('74')
  const [tiempo, setTiempo] = useState('130')
  const [tema, setTema] = useState('Sistema digestivo')
  const [errores, setErrores] = useState('conceptos, lectura')
  const [estado, setEstado] = useState('idle')
  const [resultado, setResultado] = useState(null)

  async function enviarWebhook(cuerpoEnviado) {
    setEstado('cargando')
    try {
      const response = await fetch(`${API_BASE}/integraciones/quizizz/webhook`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-Role-Token': token },
        body: JSON.stringify(cuerpoEnviado),
      })
      if (!response.ok) throw new Error(response.status === 401 ? 'Token de integración inválido.' : `Error: ${response.status}`)
      const data = await response.json()
      setResultado(data)
      setEstado('ok')
    } catch (error) {
      setResultado(error.message)
      setEstado('error')
    }
  }

  function onTerminarQuiz(resultadoQuiz) {
    const id = studentId.trim() || 'A01'
    enviarWebhook({
      student_id: id,
      nombre: nombre.trim() || null,
      score: resultadoQuiz.score,
      materia: resultadoQuiz.ultimaMateria || 'Ciencias Naturales',
      tema: resultadoQuiz.ultimoTema || 'Simulación de quiz',
      quiz_id: 'quiz_player_demo',
      time_spent: resultadoQuiz.time_spent,
      errors: resultadoQuiz.errors,
      answers: [],
      correct_answers: resultadoQuiz.correct_answers,
      incorrect_answers: resultadoQuiz.incorrect_answers,
    })
  }

  function probarManual() {
    const id = studentId.trim() || 'A01'
    const materia = 'Ciencias Naturales'
    const temaFinal = tema.trim() ? `${materia} - ${tema.trim()}` : materia
    enviarWebhook({
      student_id: id,
      nombre: nombre.trim() || null,
      score: parseFloat(score || '74'),
      materia,
      tema: temaFinal,
      quiz_id: quizId.trim() || 'quiz_456',
      time_spent: parseFloat(tiempo || '130'),
      errors: parseErrorsFromText(errores),
      answers: [
        { question: 'Pregunta 1', correct: true },
        { question: 'Pregunta 2', correct: false },
      ],
    })
  }

  return (
    <div className="bg-white border border-stone-200 rounded-xl p-3.5 flex flex-col gap-2.5">
      <h5 className="flex items-center gap-2 font-semibold text-stone-800">
        <Puzzle size={17} className="text-brand-600" />
        Quizizz
      </h5>

      <QuizPlayer preguntas={PREGUNTAS_QUIZ} onTerminar={onTerminarQuiz} />

      <ResultadoIntegracion estado={estado} resultado={resultado} />

      <details className="border-t border-stone-200 pt-2.5">
        <summary className="text-xs font-medium text-stone-500 cursor-pointer select-none">
          Modo avanzado: forzar valores manualmente
        </summary>
        <div className="flex flex-col gap-2.5 mt-2.5">
          <div className="grid grid-cols-2 gap-2">
            <Campo label="Quiz ID">
              <input type="text" value={quizId} onChange={(e) => setQuizId(e.target.value)} className="border border-stone-200 rounded-lg px-2.5 py-2 text-sm" />
            </Campo>
            <Campo label="Puntaje (0-100)">
              <input type="number" min="0" max="100" value={score} onChange={(e) => setScore(e.target.value)} className="border border-stone-200 rounded-lg px-2.5 py-2 text-sm" />
            </Campo>
            <Campo label="Tiempo (segundos)">
              <input type="number" min="0" value={tiempo} onChange={(e) => setTiempo(e.target.value)} className="border border-stone-200 rounded-lg px-2.5 py-2 text-sm" />
            </Campo>
            <Campo label="Tema">
              <input type="text" value={tema} onChange={(e) => setTema(e.target.value)} className="border border-stone-200 rounded-lg px-2.5 py-2 text-sm" />
            </Campo>
            <div className="col-span-2">
              <Campo label="Errores detectados (separados por coma)">
                <textarea value={errores} onChange={(e) => setErrores(e.target.value)} className="w-full border border-stone-200 rounded-lg px-2.5 py-2 text-sm min-h-14 resize-y" />
              </Campo>
            </div>
          </div>
          <button onClick={probarManual} className="bg-stone-100 hover:bg-stone-200 text-stone-700 rounded-lg py-2.5 text-sm font-semibold transition-colors">
            Probar conexión con Quizizz
          </button>
        </div>
      </details>
    </div>
  )
}

function CargaArchivoCard({ sesion, onSesionExpirada }) {
  const inputRef = useRef(null)
  const [resultado, setResultado] = useState('Listo para subir.')
  const [errores, setErrores] = useState([])

  async function cargarArchivo() {
    const input = inputRef.current
    if (!input.files || input.files.length === 0) {
      setResultado('Seleccioná un archivo primero.')
      setErrores([])
      return
    }

    const formData = new FormData()
    formData.append('archivo', input.files[0])
    setResultado('Subiendo...')
    setErrores([])

    try {
      const response = await fetchConSesion(
        `${API_BASE}/integraciones/carga-manual/upload`,
        { method: 'POST', body: formData },
        sesion.token,
        onSesionExpirada
      )
      if (!response.ok) {
        const detalle = await response.json().catch(() => ({}))
        throw new Error(detalle.detail || `Error: ${response.status}`)
      }

      const data = await response.json()
      setResultado(`${data.total_filas} filas totales - ${data.exitosas} exitosas - ${data.fallidas} fallidas`)
      setErrores(data.errores || [])
    } catch (error) {
      setResultado('Error: ' + error.message)
    }
  }

  return (
    <div className="bg-white border border-stone-200 rounded-xl p-3.5 flex flex-col gap-2.5 max-w-xl">
      <h5 className="font-semibold text-stone-800 flex items-center gap-2">
        <Upload size={17} className="text-brand-700" />
        Carga masiva de archivo
      </h5>
      <p className="text-sm text-stone-500">
        Subí un Excel/CSV con resultados (columnas: student_id, materia, tema, puntaje, y opcionalmente nombre,
        tiempo_respuesta, errores).{' '}
        <a href="/plantilla_carga_resultados.xlsx" download className="text-brand-700 underline inline-flex items-center gap-1">
          <Download size={14} />
          Descargar plantilla
        </a>
      </p>
      <input ref={inputRef} type="file" accept=".xlsx,.csv" className="text-sm" />
      <button onClick={cargarArchivo} className="bg-brand-700 hover:bg-brand-800 text-white rounded-lg py-2.5 text-sm font-semibold">
        Cargar archivo
      </button>
      <div className="bg-white border border-dashed border-stone-200 rounded-lg p-2.5 text-sm text-stone-600 min-h-14">
        {resultado}
        {errores.length > 0 && (
          <ul className="mt-2 list-disc list-inside">
            {errores.map((error, index) => (
              <li key={index}>
                Fila {error.fila}: {error.motivo}
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  )
}

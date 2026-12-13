import { useRef, useState } from 'react'
import { Gamepad2, Puzzle, Upload, Download } from 'lucide-react'
import { API_BASE, fetchConSesion } from '../api.js'

function parseErrorsFromText(texto) {
  if (!texto) return []
  return texto
    .split(',')
    .map((item) => item.trim())
    .filter(Boolean)
}

export default function IntegracionesTab({ studentId, nombre, sesion, onSesionExpirada }) {
  const [token, setToken] = useState('')

  return (
    <div className="bg-white rounded-2xl shadow-sm border border-slate-200 p-6 flex flex-col gap-5">
      <div>
        <h3 className="text-lg font-semibold text-slate-800">Simulación de integración (demo)</h3>
        <p className="text-sm text-slate-500 mt-1">
          Estos datos se ingresan aquí a mano e imitan lo que la plataforma real enviaría. No hay conexión
          real a los servidores de Kahoot/Quizizz.
        </p>
      </div>

      <div className="flex flex-wrap gap-2">
        {['Webhook JSON', 'Materia escolar', 'Retroalimentación'].map((badge) => (
          <span key={badge} className="bg-brand-50 text-brand-700 border border-brand-200 rounded-full px-3 py-1.5 text-xs">
            {badge}
          </span>
        ))}
      </div>

      <div className="flex flex-col gap-1.5">
        <label className="text-sm font-semibold text-slate-700">Token de integración</label>
        <input
          type="password"
          autoComplete="off"
          value={token}
          onChange={(event) => setToken(event.target.value)}
          placeholder="Token de servicio para estas pruebas"
          className="border-2 border-slate-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-brand-500 max-w-md"
        />
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <KahootCard studentId={studentId} nombre={nombre} token={token} />
        <QuizizzCard studentId={studentId} nombre={nombre} token={token} />
      </div>

      {sesion && <CargaArchivoCard sesion={sesion} onSesionExpirada={onSesionExpirada} />}
    </div>
  )
}

function KahootCard({ studentId, nombre, token }) {
  const [score, setScore] = useState('80')
  const [tiempo, setTiempo] = useState('95')
  const [correctas, setCorrectas] = useState('8')
  const [incorrectas, setIncorrectas] = useState('2')
  const [errores, setErrores] = useState('signos, operaciones')
  const [resultado, setResultado] = useState('Listo para probar.')
  const [json, setJson] = useState('--')

  async function probarKahoot() {
    const id = studentId.trim() || 'A01'
    const cuerpoEnviado = {
      student_id: id,
      nombre: nombre.trim() || null,
      score: parseFloat(score || '80'),
      materia: 'Matemáticas',
      tema: 'Matemáticas',
      correct_answers: parseInt(correctas || '0', 10),
      incorrect_answers: parseInt(incorrectas || '0', 10),
      time_spent: parseFloat(tiempo || '95'),
      errors: parseErrorsFromText(errores),
    }

    setResultado('Enviando a Kahoot...')

    try {
      const response = await fetch(`${API_BASE}/integraciones/kahoot/webhook`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-Role-Token': token },
        body: JSON.stringify(cuerpoEnviado),
      })
      if (!response.ok) throw new Error(`Error: ${response.status}`)
      const data = await response.json()
      setResultado(`${data.mensaje}\n${data.recomendacion}\nMateria: ${data.materia || 'N/A'} | Tema: ${data.tema || 'N/A'}`)
      setJson(
        'ENVIADO A /integraciones/kahoot/webhook:\n' +
          JSON.stringify(cuerpoEnviado, null, 2) +
          '\n\nRECIBIDO:\n' +
          JSON.stringify(data, null, 2)
      )
    } catch (error) {
      setResultado(`Error: ${error.message}`)
    }
  }

  return (
    <div className="bg-white border border-slate-200 rounded-xl p-3.5 flex flex-col gap-2.5">
      <h5 className="flex items-center gap-2 font-semibold text-slate-800">
        <Gamepad2 size={17} className="text-pink-600" />
        Kahoot
      </h5>
      <div className="grid grid-cols-2 gap-2">
        <input type="number" min="0" max="100" value={score} onChange={(e) => setScore(e.target.value)} placeholder="Score" className="border border-brand-200 rounded-lg px-2.5 py-2 text-sm" />
        <input type="number" min="0" value={tiempo} onChange={(e) => setTiempo(e.target.value)} placeholder="Tiempo (seg)" className="border border-brand-200 rounded-lg px-2.5 py-2 text-sm" />
        <input type="number" min="0" value={correctas} onChange={(e) => setCorrectas(e.target.value)} placeholder="Correctas" className="border border-brand-200 rounded-lg px-2.5 py-2 text-sm" />
        <input type="number" min="0" value={incorrectas} onChange={(e) => setIncorrectas(e.target.value)} placeholder="Incorrectas" className="border border-brand-200 rounded-lg px-2.5 py-2 text-sm" />
        <textarea value={errores} onChange={(e) => setErrores(e.target.value)} placeholder="Errores (coma separada)" className="col-span-2 border border-brand-200 rounded-lg px-2.5 py-2 text-sm min-h-14 resize-y" />
      </div>
      <button onClick={probarKahoot} className="bg-pink-700 hover:bg-pink-800 text-white rounded-lg py-2.5 text-sm font-semibold transition-colors">
        Enviar a Kahoot (simulado)
      </button>
      <div className="bg-white border border-dashed border-brand-200 rounded-lg p-2.5 text-sm text-slate-600 min-h-14 whitespace-pre-wrap">{resultado}</div>
      <details>
        <summary className="cursor-pointer text-xs text-brand-700">Ver JSON enviado / recibido</summary>
        <pre className="text-xs bg-slate-100 p-2 rounded-md overflow-x-auto whitespace-pre-wrap mt-1.5">{json}</pre>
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
  const [resultado, setResultado] = useState('Listo para probar.')
  const [json, setJson] = useState('--')

  async function probarQuizizz() {
    const id = studentId.trim() || 'A01'
    const materia = 'Ciencias Naturales'
    const temaFinal = tema.trim() ? `${materia} - ${tema.trim()}` : materia
    const cuerpoEnviado = {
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
    }

    setResultado('Enviando a Quizizz...')

    try {
      const response = await fetch(`${API_BASE}/integraciones/quizizz/webhook`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-Role-Token': token },
        body: JSON.stringify(cuerpoEnviado),
      })
      if (!response.ok) throw new Error(`Error: ${response.status}`)
      const data = await response.json()
      setResultado(`${data.mensaje}\n${data.recomendacion}\nQuiz ID: ${data.quiz_id || 'N/A'} | Materia: ${data.materia || 'N/A'}`)
      setJson(
        'ENVIADO A /integraciones/quizizz/webhook:\n' +
          JSON.stringify(cuerpoEnviado, null, 2) +
          '\n\nRECIBIDO:\n' +
          JSON.stringify(data, null, 2)
      )
    } catch (error) {
      setResultado(`Error: ${error.message}`)
    }
  }

  return (
    <div className="bg-white border border-slate-200 rounded-xl p-3.5 flex flex-col gap-2.5">
      <h5 className="flex items-center gap-2 font-semibold text-slate-800">
        <Puzzle size={17} className="text-violet-600" />
        Quizizz
      </h5>
      <div className="grid grid-cols-2 gap-2">
        <input type="text" value={quizId} onChange={(e) => setQuizId(e.target.value)} placeholder="Quiz ID" className="border border-brand-200 rounded-lg px-2.5 py-2 text-sm" />
        <input type="number" min="0" max="100" value={score} onChange={(e) => setScore(e.target.value)} placeholder="Score" className="border border-brand-200 rounded-lg px-2.5 py-2 text-sm" />
        <input type="number" min="0" value={tiempo} onChange={(e) => setTiempo(e.target.value)} placeholder="Tiempo (seg)" className="border border-brand-200 rounded-lg px-2.5 py-2 text-sm" />
        <input type="text" value={tema} onChange={(e) => setTema(e.target.value)} placeholder="Tema" className="border border-brand-200 rounded-lg px-2.5 py-2 text-sm" />
        <textarea value={errores} onChange={(e) => setErrores(e.target.value)} placeholder="Errores (coma separada)" className="col-span-2 border border-brand-200 rounded-lg px-2.5 py-2 text-sm min-h-14 resize-y" />
      </div>
      <button onClick={probarQuizizz} className="bg-violet-700 hover:bg-violet-800 text-white rounded-lg py-2.5 text-sm font-semibold transition-colors">
        Enviar a Quizizz (simulado)
      </button>
      <div className="bg-white border border-dashed border-brand-200 rounded-lg p-2.5 text-sm text-slate-600 min-h-14 whitespace-pre-wrap">{resultado}</div>
      <details>
        <summary className="cursor-pointer text-xs text-brand-700">Ver JSON enviado / recibido</summary>
        <pre className="text-xs bg-slate-100 p-2 rounded-md overflow-x-auto whitespace-pre-wrap mt-1.5">{json}</pre>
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
    <div className="bg-white border border-slate-200 rounded-xl p-3.5 flex flex-col gap-2.5">
      <h5 className="font-semibold text-slate-800 flex items-center gap-2">
        <Upload size={17} className="text-brand-700" />
        Carga masiva de archivo
      </h5>
      <p className="text-sm text-slate-500">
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
      <div className="bg-white border border-dashed border-brand-200 rounded-lg p-2.5 text-sm text-slate-600 min-h-14">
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

import { useEffect, useState } from 'react'
import { GraduationCap, Users, TrendingUp, AlertTriangle, Search } from 'lucide-react'
import { API_BASE, fetchConSesion } from '../api.js'
import Spinner from './Spinner.jsx'
import StatTile from './StatTile.jsx'

export default function DocenteTab({ sesion, onSesionExpirada }) {
  const [estudiantesDisponibles, setEstudiantesDisponibles] = useState(null)
  const [estudiantesError, setEstudiantesError] = useState('')
  const [seleccionados, setSeleccionados] = useState([])
  const [busqueda, setBusqueda] = useState('')

  const [cargando, setCargando] = useState(false)
  const [error, setError] = useState('')
  const [resumen, setResumen] = useState(null)
  const [alertas, setAlertas] = useState(null)

  useEffect(() => {
    cargarEstudiantesDisponibles()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  async function cargarEstudiantesDisponibles() {
    try {
      const response = await fetchConSesion(`${API_BASE}/docente/resumen-curso`, {}, sesion.token, onSesionExpirada)
      if (!response.ok) throw new Error(`Error: ${response.status}`)
      const data = await response.json()
      setEstudiantesDisponibles(data.estudiantes || [])
      setEstudiantesError('')
    } catch {
      setEstudiantesError('No se pudo cargar la lista de estudiantes.')
      setEstudiantesDisponibles([])
    }
  }

  function toggleSeleccion(id) {
    setSeleccionados((prev) => (prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id]))
  }

  function query() {
    return seleccionados.length > 0 ? `?student_ids=${encodeURIComponent(seleccionados.join(','))}` : ''
  }

  async function cargarResumenCurso() {
    setCargando(true)
    setError('')
    setAlertas(null)
    try {
      const response = await fetchConSesion(`${API_BASE}/docente/resumen-curso${query()}`, {}, sesion.token, onSesionExpirada)
      if (!response.ok) throw new Error(`Error: ${response.status}`)
      const data = await response.json()
      setResumen(data)
    } catch {
      setError('Error al cargar el resumen del curso.')
      setResumen(null)
    } finally {
      setCargando(false)
    }
  }

  async function cargarAlertas() {
    setCargando(true)
    setError('')
    setResumen(null)
    try {
      const response = await fetchConSesion(`${API_BASE}/docente/alertas${query()}`, {}, sesion.token, onSesionExpirada)
      if (!response.ok) throw new Error(`Error: ${response.status}`)
      const data = await response.json()
      setAlertas(data)
    } catch {
      setError('Error al cargar las alertas.')
      setAlertas(null)
    } finally {
      setCargando(false)
    }
  }

  const estudiantesFiltrados = (estudiantesDisponibles || []).filter((estudiante) => {
    const texto = busqueda.trim().toLowerCase()
    if (!texto) return true
    return (
      estudiante.student_id.toLowerCase().includes(texto) ||
      (estudiante.nombre || '').toLowerCase().includes(texto)
    )
  })

  return (
    <div className="bg-white rounded-xl shadow-sm border border-stone-200 p-6 flex flex-col gap-4">
      <div className="flex items-center gap-2">
        <GraduationCap className="text-brand-700" size={20} />
        <h3 className="text-lg font-semibold text-stone-800">Panel docente</h3>
      </div>
      <p className="text-sm text-stone-500">
        Resumen del curso completo y estudiantes que necesitan atención prioritaria.
      </p>

      <div className="flex flex-col gap-1.5 max-w-md">
        <label className="text-sm font-semibold text-stone-700">Estudiantes a incluir (vacío = todos)</label>

        {estudiantesDisponibles === null && !estudiantesError && <Spinner label="Cargando estudiantes..." />}
        {estudiantesError && <p className="text-sm text-red-600">{estudiantesError}</p>}

        {estudiantesDisponibles && estudiantesDisponibles.length === 0 && (
          <p className="text-sm text-stone-500">Todavía no hay estudiantes registrados.</p>
        )}

        {estudiantesDisponibles && estudiantesDisponibles.length > 0 && (
          <div className="border-2 border-stone-200 rounded-lg overflow-hidden">
            <div className="flex items-center gap-2 border-b border-stone-200 px-2.5 py-1.5">
              <Search size={14} className="text-stone-400 shrink-0" />
              <input
                type="text"
                value={busqueda}
                onChange={(event) => setBusqueda(event.target.value)}
                placeholder="Buscar por nombre o ID..."
                className="w-full text-sm focus:outline-none"
              />
            </div>
            <div className="max-h-48 overflow-y-auto divide-y divide-stone-100">
              {estudiantesFiltrados.length === 0 && (
                <p className="text-sm text-stone-500 px-3 py-2">Sin coincidencias.</p>
              )}
              {estudiantesFiltrados.map((estudiante) => (
                <label
                  key={estudiante.student_id}
                  className="flex items-center gap-2 px-3 py-1.5 text-sm hover:bg-stone-50 cursor-pointer"
                >
                  <input
                    type="checkbox"
                    checked={seleccionados.includes(estudiante.student_id)}
                    onChange={() => toggleSeleccion(estudiante.student_id)}
                  />
                  {estudiante.nombre ? `${estudiante.nombre} (${estudiante.student_id})` : estudiante.student_id}
                </label>
              ))}
            </div>
          </div>
        )}

        {seleccionados.length > 0 && (
          <p className="text-xs text-stone-500">{seleccionados.length} estudiante(s) seleccionado(s).</p>
        )}
      </div>

      <div className="flex gap-2.5">
        <button onClick={cargarResumenCurso} className="bg-brand-700 hover:bg-brand-800 text-white rounded-lg px-4 py-2 text-sm font-medium">
          Ver resumen del curso
        </button>
        <button onClick={cargarAlertas} className="bg-brand-700 hover:bg-brand-800 text-white rounded-lg px-4 py-2 text-sm font-medium">
          Ver alertas
        </button>
      </div>

      {cargando && <Spinner label="Cargando..." />}
      {error && <p className="text-sm text-red-600">{error}</p>}

      {resumen && (
        <div className="flex flex-col gap-4">
          <div className="grid grid-cols-2 gap-3 max-w-md">
            <StatTile label="Estudiantes" value={resumen.total_estudiantes} icon={Users} />
            <StatTile label="Promedio del curso" value={resumen.promedio_curso} icon={TrendingUp} />
          </div>
          <TablaEstudiantes estudiantes={resumen.estudiantes} />
        </div>
      )}

      {alertas && (
        <div className="flex flex-col gap-4">
          <div className="max-w-md">
            <StatTile label="Necesitan atención" value={alertas.total_alertas} icon={AlertTriangle} />
          </div>
          <TablaEstudiantes estudiantes={alertas.estudiantes_en_riesgo} conMotivos />
        </div>
      )}
    </div>
  )
}

function TablaEstudiantes({ estudiantes, conMotivos = false }) {
  if (!estudiantes || estudiantes.length === 0) {
    return <p className="text-sm text-stone-500">No hay datos para mostrar.</p>
  }

  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead>
          <tr className="text-left text-xs font-semibold text-stone-500 uppercase tracking-wide border-b border-stone-200">
            <th className="px-3 py-2.5">ID</th>
            <th className="px-3 py-2.5">Nombre</th>
            <th className="px-3 py-2.5">Nivel</th>
            <th className="px-3 py-2.5">Promedio</th>
            <th className="px-3 py-2.5">Tendencia</th>
            <th className="px-3 py-2.5">Racha</th>
            {conMotivos && <th className="px-3 py-2.5">Motivo de alerta</th>}
          </tr>
        </thead>
        <tbody className="divide-y divide-stone-100">
          {estudiantes.map((estudiante) => (
            <tr key={estudiante.student_id} className={`hover:bg-stone-50 transition-colors ${conMotivos ? 'bg-red-50/60' : ''}`}>
              <td className="px-3 py-2.5">{estudiante.student_id}</td>
              <td className="px-3 py-2.5">{estudiante.nombre || '--'}</td>
              <td className="px-3 py-2.5">{estudiante.nivel_actual}</td>
              <td className="px-3 py-2.5">{estudiante.promedio}</td>
              <td className="px-3 py-2.5">{estudiante.tendencia}</td>
              <td className="px-3 py-2.5">{estudiante.racha_dias}</td>
              {conMotivos && (
                <td className="px-3 py-2.5">
                  {(estudiante.motivos || []).map((motivo, index) => (
                    <div key={index}>{motivo}</div>
                  ))}
                </td>
              )}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

import { useState } from 'react'
import { GraduationCap } from 'lucide-react'
import { API_BASE, fetchConSesion } from '../api.js'

export default function DocenteTab({ sesion, onSesionExpirada }) {
  const [ids, setIds] = useState('')
  const [cargando, setCargando] = useState(false)
  const [error, setError] = useState('')
  const [resumen, setResumen] = useState(null)
  const [alertas, setAlertas] = useState(null)

  function query() {
    const trimmed = ids.trim()
    return trimmed ? `?student_ids=${encodeURIComponent(trimmed)}` : ''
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

  return (
    <div className="bg-white rounded-2xl shadow-sm border border-slate-200 p-6 flex flex-col gap-4">
      <div className="flex items-center gap-2">
        <GraduationCap className="text-brand-700" size={20} />
        <h3 className="text-lg font-semibold text-slate-800">Panel docente</h3>
      </div>
      <p className="text-sm text-slate-500">
        Resumen del curso completo y estudiantes que necesitan atención prioritaria.
      </p>

      <div className="flex flex-col gap-1.5 max-w-md">
        <label className="text-sm font-semibold text-slate-700">IDs de estudiantes (separados por coma, vacío = todos)</label>
        <input
          type="text"
          value={ids}
          onChange={(event) => setIds(event.target.value)}
          placeholder="Ej: A01,A02,A03"
          className="border-2 border-slate-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-brand-500"
        />
      </div>

      <div className="flex gap-2.5">
        <button onClick={cargarResumenCurso} className="bg-brand-700 hover:bg-brand-800 text-white rounded-lg px-4 py-2 text-sm font-medium">
          Ver resumen del curso
        </button>
        <button onClick={cargarAlertas} className="bg-brand-700 hover:bg-brand-800 text-white rounded-lg px-4 py-2 text-sm font-medium">
          Ver alertas
        </button>
      </div>

      {cargando && <p className="text-sm text-slate-500">Cargando...</p>}
      {error && <p className="text-sm text-red-600">{error}</p>}

      {resumen && (
        <div>
          <p className="text-sm mb-2">
            <strong>{resumen.total_estudiantes}</strong> estudiantes — Promedio del curso:{' '}
            <strong>{resumen.promedio_curso}</strong>
          </p>
          <TablaEstudiantes estudiantes={resumen.estudiantes} />
        </div>
      )}

      {alertas && (
        <div>
          <p className="text-sm mb-2">
            <strong>{alertas.total_alertas}</strong> estudiante(s) necesitan atención
          </p>
          <TablaEstudiantes estudiantes={alertas.estudiantes_en_riesgo} conMotivos />
        </div>
      )}
    </div>
  )
}

function TablaEstudiantes({ estudiantes, conMotivos = false }) {
  if (!estudiantes || estudiantes.length === 0) {
    return <p className="text-sm text-slate-500">No hay datos para mostrar.</p>
  }

  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm border-collapse">
        <thead>
          <tr className="bg-slate-100">
            <th className="border border-slate-200 px-2.5 py-2 text-left">ID</th>
            <th className="border border-slate-200 px-2.5 py-2 text-left">Nombre</th>
            <th className="border border-slate-200 px-2.5 py-2 text-left">Nivel</th>
            <th className="border border-slate-200 px-2.5 py-2 text-left">Promedio</th>
            <th className="border border-slate-200 px-2.5 py-2 text-left">Tendencia</th>
            <th className="border border-slate-200 px-2.5 py-2 text-left">Racha</th>
            {conMotivos && <th className="border border-slate-200 px-2.5 py-2 text-left">Motivo de alerta</th>}
          </tr>
        </thead>
        <tbody>
          {estudiantes.map((estudiante) => (
            <tr key={estudiante.student_id} className={conMotivos ? 'bg-red-50' : ''}>
              <td className="border border-slate-200 px-2.5 py-2">{estudiante.student_id}</td>
              <td className="border border-slate-200 px-2.5 py-2">{estudiante.nombre || '--'}</td>
              <td className="border border-slate-200 px-2.5 py-2">{estudiante.nivel_actual}</td>
              <td className="border border-slate-200 px-2.5 py-2">{estudiante.promedio}</td>
              <td className="border border-slate-200 px-2.5 py-2">{estudiante.tendencia}</td>
              <td className="border border-slate-200 px-2.5 py-2">{estudiante.racha_dias}</td>
              {conMotivos && (
                <td className="border border-slate-200 px-2.5 py-2">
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

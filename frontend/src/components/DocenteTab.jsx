import { useEffect, useState } from 'react'
import { Search, X } from 'lucide-react'
import { API_BASE, fetchConSesion, mensajeDeError } from '../api.js'
import Spinner from './Spinner.jsx'
import StatTile from './StatTile.jsx'
import ProgresoPanel from './ProgresoPanel.jsx'
import CursoSelect, { useCursoFiltro } from './CursoSelect.jsx'
import { Button, Card, EmptyState, Notice, Table, THead, Th, TBody, Tr, Td } from './ui'

async function pedir(path, sesion, onSesionExpirada) {
  const response = await fetchConSesion(`${API_BASE}${path}`, {}, sesion.token, onSesionExpirada)
  if (!response.ok) throw new Error(await mensajeDeError(response))
  return response.json()
}

export default function DocenteTab({ sesion, onSesionExpirada }) {
  const [resumen, setResumen] = useState(null)
  const [alertas, setAlertas] = useState(null)
  const [registrados, setRegistrados] = useState(null)
  const [error, setError] = useState('')
  const [busqueda, setBusqueda] = useState('')
  const [seleccionado, setSeleccionado] = useState(null)
  const { cursos, cursoId, setCursoId } = useCursoFiltro(sesion, onSesionExpirada)

  useEffect(() => {
    let cancelado = false
    const q = cursoId ? `?curso_id=${encodeURIComponent(cursoId)}` : ''
    setError('')
    Promise.all([
      pedir(`/docente/resumen-curso${q}`, sesion, onSesionExpirada),
      pedir(`/docente/alertas${q}`, sesion, onSesionExpirada),
      pedir(`/docente/estudiantes${q}`, sesion, onSesionExpirada),
    ])
      .then(([r, a, e]) => {
        if (cancelado) return
        setResumen(r)
        setAlertas(a)
        setRegistrados(e)
      })
      .catch((err) => {
        if (!cancelado) setError(err.message || 'No se pudo cargar el panel.')
      })
    return () => {
      cancelado = true
    }
  }, [sesion, onSesionExpirada, cursoId])

  if (error) return <Notice tone="danger">{error}</Notice>
  if (!resumen || !alertas || !registrados) return <Spinner label="Cargando panel..." />

  const texto = busqueda.trim().toLowerCase()
  const filtrados = registrados.filter(
    (e) => !texto || e.nombre.toLowerCase().includes(texto) || e.usuario.toLowerCase().includes(texto)
  )

  return (
    <div className="flex flex-col gap-8">
      <CursoSelect cursos={cursos} value={cursoId} onChange={(v) => { setCursoId(v); setSeleccionado(null) }} className="max-w-xs" />

      <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
        <StatTile label="Estudiantes registrados" value={registrados.length} />
        <StatTile label="Promedio del curso" value={resumen.promedio_curso} />
        <StatTile label="Necesitan atención" value={alertas.total_alertas} />
      </div>

      <Card title="Estudiantes registrados" description="Selecciona un estudiante para ver su progreso.">
        {registrados.length === 0 ? (
          <EmptyState>{cursoId ? 'Este curso aún no tiene estudiantes.' : 'Todavía no hay estudiantes registrados.'}</EmptyState>
        ) : (
          <>
            <div className="flex items-center gap-2 border border-line-strong rounded-lg px-3 py-2 max-w-sm">
              <Search size={14} className="text-ink-faint shrink-0" />
              <input
                type="text"
                aria-label="Buscar estudiante"
                value={busqueda}
                onChange={(event) => setBusqueda(event.target.value)}
                placeholder="Buscar por nombre o usuario..."
                className="w-full text-sm bg-transparent focus:outline-none"
              />
            </div>
            {filtrados.length === 0 ? (
              <EmptyState>Sin coincidencias.</EmptyState>
            ) : (
              <Table>
                <THead>
                  <Th>Nombre</Th>
                  <Th>Usuario</Th>
                  <Th align="right">Intentos</Th>
                  <Th align="right">Promedio</Th>
                  <Th />
                </THead>
                <TBody>
                  {filtrados.map((e) => (
                    <Tr key={e.student_id} className={seleccionado?.student_id === e.student_id ? 'bg-moss-50/60' : ''}>
                      <Td>{e.nombre}</Td>
                      <Td>{e.usuario}</Td>
                      <Td align="right" numeric>
                        {e.intentos}
                      </Td>
                      <Td align="right" numeric>
                        {e.promedio}
                      </Td>
                      <Td align="right">
                        <Button variant="secondary" size="sm" onClick={() => setSeleccionado(e)}>
                          Ver progreso
                        </Button>
                      </Td>
                    </Tr>
                  ))}
                </TBody>
              </Table>
            )}
          </>
        )}
      </Card>

      {seleccionado && (
        <Card
          title={`Progreso de ${seleccionado.nombre}`}
          description={`@${seleccionado.usuario}`}
          actions={
            <Button variant="ghost" size="sm" onClick={() => setSeleccionado(null)} aria-label="Cerrar detalle">
              <X size={14} />
              Cerrar
            </Button>
          }
        >
          <ProgresoPanel sesion={sesion} onSesionExpirada={onSesionExpirada} studentId={seleccionado.student_id} />
        </Card>
      )}

      <Card title="Alertas" description="Estudiantes que necesitan atención prioritaria.">
        <TablaEstudiantes estudiantes={alertas.estudiantes_en_riesgo} conMotivos />
      </Card>

      <Card title="Resumen del curso">
        <TablaEstudiantes estudiantes={resumen.estudiantes} />
      </Card>
    </div>
  )
}

function TablaEstudiantes({ estudiantes, conMotivos = false }) {
  if (!estudiantes || estudiantes.length === 0) {
    return <EmptyState>No hay datos para mostrar.</EmptyState>
  }

  return (
    <Table>
      <THead>
        <Th>ID</Th>
        <Th>Nombre</Th>
        <Th>Nivel</Th>
        <Th>Promedio</Th>
        <Th>Tendencia</Th>
        <Th>Racha</Th>
        {conMotivos && <Th>Motivo de alerta</Th>}
      </THead>
      <TBody>
        {estudiantes.map((estudiante) => (
          <Tr key={estudiante.student_id} tone={conMotivos ? 'danger' : undefined}>
            <Td>{estudiante.student_id}</Td>
            <Td>{estudiante.nombre || '--'}</Td>
            <Td>{estudiante.nivel_actual}</Td>
            <Td numeric>{estudiante.promedio}</Td>
            <Td>{estudiante.tendencia}</Td>
            <Td numeric>{estudiante.racha_dias}</Td>
            {conMotivos && (
              <Td>
                {(estudiante.motivos || []).map((motivo, index) => (
                  <div key={index}>{motivo}</div>
                ))}
              </Td>
            )}
          </Tr>
        ))}
      </TBody>
    </Table>
  )
}

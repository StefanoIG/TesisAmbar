import { useEffect, useState } from 'react'
import { API_BASE, fetchConSesion, formatearFecha, mensajeDeError } from '../api.js'
import Spinner from './Spinner.jsx'
import StatTile from './StatTile.jsx'
import { Badge, EmptyState, Notice, Table, THead, Th, TBody, Tr, Td } from './ui'

// Progreso de un estudiante: lo propio (sin studentId) o el de otro (docente/admin, con studentId).
// `recarga` cambia cuando el caller quiere forzar una nueva lectura.
export default function ProgresoPanel({ sesion, onSesionExpirada, studentId, recarga = 0 }) {
  const [datos, setDatos] = useState(null)
  const [error, setError] = useState('')

  useEffect(() => {
    let cancelado = false
    async function cargar() {
      setError('')
      const query = studentId ? `?student_id=${encodeURIComponent(studentId)}` : ''
      try {
        const [rHist, rStats] = await Promise.all([
          fetchConSesion(`${API_BASE}/estudiante/historial${query}`, {}, sesion.token, onSesionExpirada),
          fetchConSesion(`${API_BASE}/estudiante/estadisticas${query}`, {}, sesion.token, onSesionExpirada),
        ])
        if (!rHist.ok) throw new Error(await mensajeDeError(rHist, 'No se pudo cargar el progreso.'))
        if (!rStats.ok) throw new Error(await mensajeDeError(rStats, 'No se pudo cargar el progreso.'))
        const [historial, estadisticas] = await Promise.all([rHist.json(), rStats.json()])
        if (!cancelado) setDatos({ historial, estadisticas })
      } catch (err) {
        if (!cancelado) {
          setError(err.message)
          setDatos(null)
        }
      }
    }
    setDatos(null)
    cargar()
    return () => {
      cancelado = true
    }
  }, [studentId, recarga, sesion.token, onSesionExpirada])

  if (error) return <Notice tone="danger">{error}</Notice>
  if (!datos) return <Spinner label="Cargando progreso..." />

  const { historial, estadisticas } = datos
  const promedio = historial.promedio_puntaje != null ? historial.promedio_puntaje.toFixed(1) : '--'
  const intentos = estadisticas.ultimos_intentos || []
  const errores = estadisticas.errores_frecuentes || []

  return (
    <div className="flex flex-col gap-5">
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
        <StatTile label="Puntos totales" value={historial.puntos_totales} />
        <StatTile label="Racha" value={`${historial.racha_dias} días`} />
        <StatTile label="Nivel" value={historial.nivel_actual} />
        <StatTile label="Promedio" value={promedio} />
      </div>

      <div className="flex flex-wrap items-center gap-x-6 gap-y-2 text-sm text-ink-muted">
        <span>
          Intentos: <span className="text-ink tnum">{estadisticas.total_intentos}</span>
        </span>
        <span>
          Tendencia: <span className="text-ink">{estadisticas.tendencia}</span>
        </span>
        <span>
          Logros: <span className="text-ink tnum">{estadisticas.logros_desbloqueados}</span>
        </span>
        {errores.length > 0 && (
          <span className="flex flex-wrap items-center gap-1.5">
            Errores frecuentes:
            {errores.map((item) => (
              <Badge key={item} tone="clay">
                {item}
              </Badge>
            ))}
          </span>
        )}
      </div>

      <section className="flex flex-col gap-2">
        <h3 className="text-base font-semibold text-ink">Últimos intentos</h3>
        {intentos.length === 0 ? (
          <EmptyState>Todavía no hay intentos registrados.</EmptyState>
        ) : (
          <Table>
            <THead>
              <Th>Fecha</Th>
              <Th>Tema</Th>
              <Th align="right">Puntaje</Th>
              <Th align="right">Tiempo (s)</Th>
            </THead>
            <TBody>
              {intentos.map((intento, index) => (
                <Tr key={index}>
                  <Td numeric>{formatearFecha(intento.fecha)}</Td>
                  <Td>{intento.tema || '--'}</Td>
                  <Td align="right" numeric>
                    {intento.puntaje}
                  </Td>
                  <Td align="right" numeric>
                    {intento.tiempo ?? '--'}
                  </Td>
                </Tr>
              ))}
            </TBody>
          </Table>
        )}
      </section>
    </div>
  )
}

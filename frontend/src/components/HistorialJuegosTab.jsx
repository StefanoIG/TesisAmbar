import { useEffect, useState } from 'react'
import { ArrowLeft, Download } from 'lucide-react'
import { API_BASE, descargarArchivo, fetchConSesion, formatearFecha, mensajeDeError } from '../api.js'
import Spinner from './Spinner.jsx'
import CursoSelect, { etiquetaCurso, useCursoFiltro } from './CursoSelect.jsx'
import StatTile from './StatTile.jsx'
import { LETRAS_OPCION } from '../hooks.js'
import { Badge, Button, Card, EmptyState, Notice, Table, THead, Th, TBody, Tr, Td } from './ui'

const ESTADOS = { terminado: 'Terminada', en_curso: 'En curso', esperando: 'En espera' }
const pct = (valor) => (valor == null ? '--' : `${Math.round(valor)}%`)

export default function HistorialJuegosTab({ sesion, onSesionExpirada }) {
  const [pinAbierto, setPinAbierto] = useState(null)
  if (pinAbierto) {
    return (
      <DetalleJuego pin={pinAbierto} sesion={sesion} onSesionExpirada={onSesionExpirada} onVolver={() => setPinAbierto(null)} />
    )
  }
  return <ListaJuegos sesion={sesion} onSesionExpirada={onSesionExpirada} onAbrir={setPinAbierto} />
}

function ListaJuegos({ sesion, onSesionExpirada, onAbrir }) {
  const [juegos, setJuegos] = useState(null)
  const [error, setError] = useState('')
  const { cursos, cursoId, setCursoId } = useCursoFiltro(sesion, onSesionExpirada)

  useEffect(() => {
    let cancelado = false
    setError('')
    async function cargar() {
      try {
        const q = cursoId ? `?curso_id=${encodeURIComponent(cursoId)}` : ''
        const response = await fetchConSesion(`${API_BASE}/docente/juegos${q}`, {}, sesion.token, onSesionExpirada)
        if (!response.ok) throw new Error(await mensajeDeError(response, 'No se pudo cargar el historial.'))
        const data = await response.json()
        if (!cancelado) setJuegos(data)
      } catch (err) {
        if (!cancelado) setError(err.message)
      }
    }
    cargar()
    return () => {
      cancelado = true
    }
  }, [sesion.token, onSesionExpirada, cursoId])

  const selector = <CursoSelect cursos={cursos} value={cursoId} onChange={setCursoId} className="max-w-xs" />

  if (error) return <Notice tone="danger">{error}</Notice>
  if (!juegos) return <Spinner label="Cargando historial..." />
  if (juegos.length === 0) {
    return (
      <div className="flex flex-col gap-4">
        {selector}
        <EmptyState title="Todavía no hay partidas">
          {cursoId
            ? 'Este curso no tiene partidas. Elige otro curso o crea una partida desde Juego en vivo.'
            : 'Cuando termines un juego en vivo, sus resultados aparecerán aquí.'}
        </EmptyState>
      </div>
    )
  }

  return (
    <div className="flex flex-col gap-4">
    {selector}
    <Table>
      <THead>
        <Th>Fecha</Th>
        <Th>Cuestionario</Th>
        <Th>Curso</Th>
        <Th>Estado</Th>
        <Th align="right">Participantes</Th>
        <Th align="right">Invitados</Th>
        <Th align="right">Promedio</Th>
        <Th />
      </THead>
      <TBody>
        {juegos.map((j) => (
          <Tr key={j.pin}>
            <Td numeric>{formatearFecha(j.creado_en)}</Td>
            <Td>
              <span className="font-medium">{j.titulo || '--'}</span>
              <span className="block text-xs text-ink-faint tnum">PIN {j.pin}</span>
            </Td>
            <Td>{j.curso ? etiquetaCurso(j.curso) : <span className="text-ink-faint">Sin curso</span>}</Td>
            <Td>
              <Badge tone={j.estado === 'terminado' ? 'moss' : 'warning'}>{ESTADOS[j.estado] || j.estado}</Badge>
            </Td>
            <Td align="right" numeric>
              {j.participantes}
            </Td>
            <Td align="right" numeric>
              {j.invitados}
            </Td>
            <Td align="right" numeric>
              {pct(j.promedio_aciertos_pct)}
            </Td>
            <Td align="right">
              <Button variant="secondary" size="sm" onClick={() => onAbrir(j.pin)}>
                Ver detalle
              </Button>
            </Td>
          </Tr>
        ))}
      </TBody>
    </Table>
    </div>
  )
}

function DetalleJuego({ pin, sesion, onSesionExpirada, onVolver }) {
  const [datos, setDatos] = useState(null)
  const [error, setError] = useState('')
  const [exportando, setExportando] = useState(false)
  const [errorExport, setErrorExport] = useState('')

  useEffect(() => {
    let cancelado = false
    async function cargar() {
      try {
        const response = await fetchConSesion(
          `${API_BASE}/docente/juegos/${encodeURIComponent(pin)}`,
          {},
          sesion.token,
          onSesionExpirada
        )
        if (!response.ok) throw new Error(await mensajeDeError(response, 'No se pudo cargar la partida.'))
        const data = await response.json()
        if (!cancelado) setDatos(data)
      } catch (err) {
        if (!cancelado) setError(err.message)
      }
    }
    cargar()
    return () => {
      cancelado = true
    }
  }, [pin, sesion.token, onSesionExpirada])

  async function exportar() {
    setExportando(true)
    setErrorExport('')
    try {
      await descargarArchivo(`/docente/juegos/${encodeURIComponent(pin)}/exportar`, sesion.token, onSesionExpirada, `partida-${pin}.xlsx`)
    } catch (err) {
      setErrorExport(err.message)
    } finally {
      setExportando(false)
    }
  }

  const barra = (
    <div className="flex flex-wrap items-center justify-between gap-3">
      <Button variant="ghost" onClick={onVolver}>
        <ArrowLeft size={15} />
        Volver al historial
      </Button>
      <Button variant="secondary" onClick={exportar} disabled={exportando || !datos}>
        <Download size={15} />
        {exportando ? 'Exportando...' : 'Exportar a Excel'}
      </Button>
    </div>
  )

  if (error) {
    return (
      <div className="flex flex-col gap-4">
        {barra}
        <Notice tone="danger">{error}</Notice>
      </div>
    )
  }
  if (!datos) {
    return (
      <div className="flex flex-col gap-4">
        {barra}
        <Spinner label="Cargando partida..." />
      </div>
    )
  }

  const { juego, ranking, preguntas } = datos
  const mejor = ranking.reduce((max, r) => (r.puntaje > max ? r.puntaje : max), 0)

  return (
    <div className="flex flex-col gap-8">
      {barra}
      {errorExport && <Notice tone="danger">{errorExport}</Notice>}

      <header className="flex flex-col gap-1">
        <h2 className="font-display text-2xl font-medium text-ink tracking-tight">{juego.titulo || 'Partida'}</h2>
        <p className="text-sm text-ink-muted tnum">
          PIN {juego.pin} · {formatearFecha(juego.creado_en)} · {juego.total_preguntas} preguntas ·{' '}
          {juego.tiempo_por_pregunta}s por pregunta · {juego.permitir_invitados ? 'con invitados' : 'solo con cuenta'}
          {juego.curso ? ` · Curso: ${etiquetaCurso(juego.curso)}` : ''}
        </p>
      </header>

      <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
        <StatTile label="Participantes" value={juego.participantes} />
        <StatTile label="Promedio de aciertos" value={pct(juego.promedio_aciertos_pct)} />
        <StatTile label="Mejor puntaje" value={mejor} />
      </div>

      <section className="flex flex-col gap-3">
        <h3 className="text-base font-semibold text-ink">Ranking</h3>
        {ranking.length === 0 ? (
          <EmptyState>Nadie participó en esta partida.</EmptyState>
        ) : (
          <Table>
            <THead>
              <Th>#</Th>
              <Th>Apodo</Th>
              <Th>Estudiante</Th>
              <Th align="right">Aciertos</Th>
              <Th align="right">Puntaje</Th>
            </THead>
            <TBody>
              {ranking.map((r, i) => (
                <Tr key={`${r.apodo}-${i}`}>
                  <Td numeric>{r.posicion}</Td>
                  <Td>{r.apodo}</Td>
                  <Td>
                    {r.es_invitado ? (
                      <Badge>Invitado</Badge>
                    ) : (
                      <>
                        {r.nombre || '--'}
                        {r.usuario && <span className="text-xs text-ink-muted ml-1.5">@{r.usuario}</span>}
                      </>
                    )}
                  </Td>
                  <Td align="right" numeric>
                    {r.aciertos}/{r.total}
                  </Td>
                  <Td align="right" numeric className="font-medium">
                    {r.puntaje}
                  </Td>
                </Tr>
              ))}
            </TBody>
          </Table>
        )}
      </section>

      <section className="flex flex-col gap-3">
        <h3 className="text-base font-semibold text-ink">Detalle por pregunta</h3>
        {preguntas.map((q) => (
          <PreguntaStats key={q.index} q={q} />
        ))}
      </section>
    </div>
  )
}

function PreguntaStats({ q }) {
  const maximo = Math.max(1, ...q.distribucion)
  return (
    <Card bodyClassName="p-5">
      <div className="flex items-start justify-between gap-4">
        <p className="text-sm font-medium text-ink">
          <span className="tnum text-ink-muted mr-1.5">{q.index + 1}.</span>
          {q.enunciado}
        </p>
        <div className="text-right shrink-0">
          <p className="font-display text-2xl text-ink tnum leading-none">{pct(q.pct_aciertos)}</p>
          <p className="text-xs text-ink-muted mt-1">de aciertos</p>
        </div>
      </div>
      <ul className="flex flex-col gap-2 -mt-2">
        {q.opciones.map((opcion, i) => {
          const correcta = i === q.correcta_index
          const cuenta = q.distribucion[i] || 0
          return (
            <li key={i} className="flex items-center gap-3 text-sm">
              <span className={`w-5 shrink-0 tnum ${correcta ? 'font-semibold text-moss-700' : 'text-ink-muted'}`}>
                {LETRAS_OPCION[i] || i + 1}
              </span>
              <span className={`w-1/3 min-w-0 truncate ${correcta ? 'font-medium text-ink' : 'text-ink-muted'}`} title={opcion}>
                {opcion}
              </span>
              <div className="flex-1 h-2 bg-line rounded-full overflow-hidden" aria-hidden="true">
                <div
                  className={`h-full rounded-full ${correcta ? 'bg-moss-500' : 'bg-ink-faint'}`}
                  style={{ width: `${(cuenta / maximo) * 100}%` }}
                />
              </div>
              <span className="w-8 text-right tnum text-ink">{cuenta}</span>
              {correcta && <span className="sr-only">(respuesta correcta)</span>}
            </li>
          )
        })}
      </ul>
    </Card>
  )
}

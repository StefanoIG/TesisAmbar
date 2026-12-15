import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { AlertTriangle, Clock, Compass, Download, Lightbulb, RotateCw } from 'lucide-react'
import { API_BASE, descargarArchivo, fetchConSesion, formatearFecha, mensajeDeError } from '../api.js'
import { etiquetaEstadoTema, plural, tonoEstadoTema } from '../formatters.js'
import { animate, DURATION, EASE, stagger, useAnimeScope, useEntrance } from '../motion.js'
import Spinner from './Spinner.jsx'
import SubNav, { SubNavPanel } from './SubNav.jsx'
import CursoSelect, { etiquetaCurso, useCursoFiltro } from './CursoSelect.jsx'
import StatTile from './StatTile.jsx'
import { LETRAS_OPCION } from '../hooks.js'
import { Badge, Button, Card, EmptyState, Notice, SubViewHeader, Table, THead, Th, TBody, Tr, Td } from './ui'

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
  const [cargando, setCargando] = useState(true)
  const [error, setError] = useState('')
  const { cursos, cursoId, setCursoId } = useCursoFiltro(sesion, onSesionExpirada)

  const cargar = useCallback(async () => {
    setCargando(true)
    setError('')
    try {
      const q = cursoId ? `?curso_id=${encodeURIComponent(cursoId)}` : ''
      const response = await fetchConSesion(`${API_BASE}/docente/juegos${q}`, {}, sesion.token, onSesionExpirada)
      if (!response.ok) throw new Error(await mensajeDeError(response, 'No se pudo cargar el historial.'))
      const data = await response.json()
      setJuegos(data)
    } catch (err) {
      setError(err.message)
    } finally {
      setCargando(false)
    }
  }, [sesion.token, onSesionExpirada, cursoId])

  useEffect(() => {
    cargar()
  }, [cargar])

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <CursoSelect cursos={cursos} value={cursoId} onChange={setCursoId} className="max-w-xs w-full" />
        {cargando && juegos !== null && <Spinner label="Actualizando historial..." />}
      </div>

      {error && (
        <Notice tone="danger">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <span>{error}</span>
            <Button variant="secondary" size="sm" onClick={cargar} disabled={cargando}>
              <RotateCw size={13} />
              Reintentar
            </Button>
          </div>
        </Notice>
      )}

      {!juegos && !error && <Spinner label="Cargando historial..." />}

      {juegos && juegos.length === 0 && (
        <EmptyState title="Todavía no hay partidas">
          {cursoId
            ? 'Este curso no tiene partidas. Elige otro curso o crea una partida desde Juego en vivo.'
            : 'Cuando termines un juego en vivo, sus resultados aparecerán aquí.'}
        </EmptyState>
      )}

      {juegos && juegos.length > 0 && (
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
      )}
    </div>
  )
}

function DetalleJuego({ pin, sesion, onSesionExpirada, onVolver }) {
  const [datos, setDatos] = useState(null)
  const [seccionActiva, setSeccionActiva] = useState('resumen')
  const [error, setError] = useState('')
  const [exportando, setExportando] = useState(false)
  const [errorExport, setErrorExport] = useState('')
  const detailRef = useRef(null)

  useEffect(() => {
    setSeccionActiva('resumen')
  }, [pin])

  const secciones = useMemo(
    () => [
      { id: 'resumen', label: 'Resumen y ranking', badge: datos?.ranking?.length ?? 0, badgeTone: 'neutral' },
      { id: 'preguntas', label: 'Preguntas', badge: datos?.preguntas?.length ?? 0, badgeTone: 'neutral' },
    ],
    [datos?.ranking?.length, datos?.preguntas?.length]
  )

  useEntrance(detailRef, { y: 10, duration: DURATION.normal, ease: EASE.out, enabled: Boolean(datos) }, [Boolean(datos), pin])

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

  if (error) {
    return (
      <div className="flex flex-col gap-4">
        <SubViewHeader backLabel="Volver al historial" onBack={onVolver} />
        <Notice tone="danger">{error}</Notice>
      </div>
    )
  }
  if (!datos) {
    return (
      <div className="flex flex-col gap-4">
        <SubViewHeader backLabel="Volver al historial" onBack={onVolver} />
        <Spinner label="Cargando partida..." />
      </div>
    )
  }

  const { juego, ranking, preguntas, analisis_pedagogico: analisis } = datos
  const mejor = ranking.reduce((max, r) => (r.puntaje > max ? r.puntaje : max), 0)
  const subtitulo = [
    `PIN ${juego.pin}`,
    formatearFecha(juego.creado_en),
    plural(juego.total_preguntas, 'pregunta', 'preguntas'),
    `${juego.tiempo_por_pregunta}s por pregunta`,
    juego.permitir_invitados ? 'con invitados' : 'solo con cuenta',
    juego.curso ? `Curso: ${etiquetaCurso(juego.curso)}` : null,
  ]
    .filter(Boolean)
    .join(' · ')

  return (
    <div ref={detailRef} className="flex flex-col gap-6">
      <SubViewHeader
        backLabel="Volver al historial"
        onBack={onVolver}
        title={juego.titulo || 'Partida'}
        badges={<Badge tone={juego.estado === 'terminado' ? 'moss' : 'warning'}>{ESTADOS[juego.estado] || juego.estado}</Badge>}
        subtitle={subtitulo}
        actions={
          <Button variant="secondary" onClick={exportar} disabled={exportando}>
            <Download size={15} />
            {exportando ? 'Exportando...' : 'Exportar a Excel'}
          </Button>
        }
      />

      {errorExport && <Notice tone="danger">{errorExport}</Notice>}

      <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
        <StatTile label="Participantes" value={juego.participantes} />
        <StatTile label="Promedio de aciertos" value={pct(juego.promedio_aciertos_pct)} />
        <StatTile label="Mejor puntaje" value={mejor} />
      </div>

      <SubNav secciones={secciones} activa={seccionActiva} onChange={setSeccionActiva} />

      <SubNavPanel key={seccionActiva}>
        {seccionActiva === 'resumen' && (
          <>
            {analisis && <AnalisisPedagogicoPartida analisis={analisis} />}

            <Card title="Ranking">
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
            </Card>
          </>
        )}

        {seccionActiva === 'preguntas' && (
          <div className="flex flex-col gap-3">
            {preguntas.length === 0 ? (
              <EmptyState>Esta partida no tiene preguntas registradas.</EmptyState>
            ) : (
              preguntas.map((q) => <PreguntaStats key={q.index} q={q} />)
            )}
          </div>
        )}
      </SubNavPanel>
    </div>
  )
}

function AnalisisPedagogicoPartida({ analisis }) {
  const recomendaciones = analisis.recomendaciones_clase || []
  const resumenTemas = analisis.resumen_temas || []

  if (recomendaciones.length === 0 && resumenTemas.length === 0) return null

  return (
    <Card
      title="Análisis pedagógico de la partida"
      icon={Compass}
      description="Síntesis automática de qué conviene reforzar en clase según los aciertos, tiempos y distractores elegidos."
    >
      {recomendaciones.length > 0 && (
        <div className="rounded-lg border border-moss-200 bg-moss-50/60 p-4 flex flex-col gap-2">
          <h4 className="text-sm font-semibold text-moss-800 flex items-center gap-1.5">
            <Lightbulb size={15} className="text-moss-600 shrink-0" aria-hidden="true" />
            Qué repasar en clase
          </h4>
          <ul className="space-y-1.5 text-sm text-ink">
            {recomendaciones.map((rec, idx) => (
              <li key={idx} className="flex items-start gap-2">
                <span className="w-1.5 h-1.5 rounded-full bg-moss-500 shrink-0 mt-2" aria-hidden="true" />
                <span>{rec}</span>
              </li>
            ))}
          </ul>
        </div>
      )}

      {resumenTemas.length > 0 && (
        <div className="flex flex-col gap-2.5">
          <h4 className="text-sm font-semibold text-ink">Aciertos por tema</h4>
          <div className="flex flex-wrap gap-2.5">
            {resumenTemas.map((t, idx) => (
              <div
                key={`${t.tema}-${idx}`}
                className="rounded-lg border border-line bg-paper/60 px-3.5 py-2 flex items-center gap-2.5 text-xs"
              >
                <span className="font-medium text-ink">{t.tema}</span>
                <span className="font-semibold text-ink tnum">{Math.round(t.pct_aciertos_promedio)}%</span>
                <Badge tone={tonoEstadoTema(t.estado)}>{etiquetaEstadoTema(t.estado)}</Badge>
                {t.tiempo_promedio_s != null && (
                  <span className="text-ink-muted tnum">{Number(t.tiempo_promedio_s).toFixed(1)}s prom.</span>
                )}
              </div>
            ))}
          </div>
        </div>
      )}
    </Card>
  )
}

function PreguntaStats({ q }) {
  const listRef = useRef(null)
  const maximo = Math.max(1, ...q.distribucion)
  const distractor = q.distractor_dominante || null

  useAnimeScope(
    listRef,
    () => {
      const root = listRef.current
      if (!root) return
      const bars = root.querySelectorAll('[data-dist-bar]')
      if (bars.length) {
        animate(bars, {
          scaleX: [0, 1],
          delay: stagger(55),
          duration: DURATION.slow,
          ease: EASE.expo,
        })
      }
    },
    [q.index, q.distribucion]
  )

  return (
    <Card bodyClassName="p-5 gap-4">
      <div className="flex items-start justify-between gap-4">
        <div className="flex flex-col gap-2 min-w-0">
          <p className="text-sm font-medium text-ink">
            <span className="tnum text-ink-muted mr-1.5">{q.index + 1}.</span>
            {q.enunciado}
          </p>
          <div className="flex flex-wrap items-center gap-2 text-xs text-ink-muted">
            {q.tema && <Badge>{q.tema}</Badge>}
            {q.tiempo_promedio_s != null && (
              <span className="inline-flex items-center gap-1 tnum">
                <Clock size={12} className="text-ink-faint" aria-hidden="true" />
                {Number(q.tiempo_promedio_s).toFixed(1)}s prom.
              </span>
            )}
            {q.sin_responder > 0 && (
              <Badge tone="warning" className="tnum">
                {q.sin_responder} sin responder
              </Badge>
            )}
          </div>
        </div>
        <div className="text-right shrink-0">
          <p className="font-display text-2xl text-ink tnum leading-none">{pct(q.pct_aciertos)}</p>
          <p className="text-xs text-ink-muted mt-1">de aciertos</p>
        </div>
      </div>

      <ul ref={listRef} className="flex flex-col gap-2">
        {q.opciones.map((opcion, i) => {
          const correcta = i === q.correcta_index
          const esDistractor = distractor && distractor.opcion_index === i
          const cuenta = q.distribucion[i] || 0
          return (
            <li key={i} className="flex items-center gap-3 text-sm">
              <span
                className={`w-5 shrink-0 tnum ${
                  correcta ? 'font-semibold text-moss-700' : esDistractor ? 'font-semibold text-clay-600' : 'text-ink-muted'
                }`}
              >
                {LETRAS_OPCION[i] || i + 1}
              </span>
              <span
                className={`w-1/3 min-w-0 truncate ${
                  correcta ? 'font-medium text-ink' : esDistractor ? 'font-medium text-clay-700' : 'text-ink-muted'
                }`}
                title={opcion}
              >
                {opcion}
              </span>
              <div className="flex-1 h-2 bg-line rounded-full overflow-hidden" aria-hidden="true">
                <div
                  data-dist-bar=""
                  className={`h-full rounded-full ${
                    correcta ? 'bg-moss-500' : esDistractor ? 'bg-clay-500' : 'bg-ink-faint'
                  }`}
                  style={{ width: `${(cuenta / maximo) * 100}%`, transformOrigin: 'left' }}
                />
              </div>
              <span className="w-8 text-right tnum text-ink">{cuenta}</span>
              {correcta && <span className="sr-only">(respuesta correcta)</span>}
            </li>
          )
        })}
      </ul>

      {distractor && (
        <Notice tone="warning" icon={AlertTriangle}>
          <span className="font-semibold">Posible error conceptual: </span>
          la opción{' '}
          <span className="font-semibold">
            {LETRAS_OPCION[distractor.opcion_index] || distractor.opcion_index + 1} («{distractor.texto}»)
          </span>{' '}
          concentró{' '}
          <span className="tnum font-medium">
            {plural(distractor.votos, 'respuesta', 'respuestas')} ({Math.round(distractor.porcentaje)}%)
          </span>
          .
        </Notice>
      )}
    </Card>
  )
}

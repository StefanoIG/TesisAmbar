import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { Award, CheckCircle2, Clock, Flame, Gauge, Target, TrendingUp } from 'lucide-react'
import { formatearFecha, pedirJson } from '../api.js'
import {
  animate,
  createTimeline,
  DURATION,
  EASE,
  prefersReducedMotion,
  stagger,
  svg,
  useAnimeScope,
  utils,
} from '../motion.js'
import {
  etiquetaEstadoTema,
  etiquetaInsignia,
  etiquetaNivel,
  etiquetaOrigen,
  etiquetaPerfilVelocidad,
  etiquetaSeveridad,
  etiquetaTendencia,
  plural,
  tonoEstadoTema,
  tonoPerfilVelocidad,
  tonoSeveridad,
  tonoTendencia,
} from '../formatters.js'
import Spinner from './Spinner.jsx'
import StatTile from './StatTile.jsx'
import { Badge, EmptyState, Notice, Table, THead, Th, TBody, Tr, Td } from './ui'

// Hook compartido para leer /estudiante/estadisticas una sola vez.
// Solo limpia `estadisticas` a null cuando cambia `studentId` (no al incrementar `recarga`),
// evitando parpadeos con spinner tras registrar un intento manual.
export function useEstadisticasEstudiante({ sesion, onSesionExpirada, studentId, recarga = 0 }) {
  const [estado, setEstado] = useState({ studentId, data: null, error: '' })

  useEffect(() => {
    let cancelado = false

    async function cargar() {
      setEstado((prev) =>
        prev.studentId === studentId ? { ...prev, error: '' } : { studentId, data: null, error: '' }
      )
      const query = studentId ? `?student_id=${encodeURIComponent(studentId)}` : ''
      try {
        const data = await pedirJson(
          `/estudiante/estadisticas${query}`,
          sesion,
          onSesionExpirada,
          'No se pudo cargar el progreso.'
        )
        if (!cancelado) setEstado({ studentId, data, error: '' })
      } catch (err) {
        if (!cancelado) {
          setEstado({ studentId, data: null, error: err.message })
        }
      }
    }

    cargar()
    return () => {
      cancelado = true
    }
  }, [studentId, recarga, sesion, onSesionExpirada])

  const esActual = estado.studentId === studentId
  return {
    estadisticas: esActual ? estado.data : null,
    error: esActual ? estado.error : '',
  }
}

export function tieneDiagnosticoEstudiante(estadisticas) {
  if (!estadisticas) return false
  const errores = estadisticas.errores_frecuentes || []
  const diagnostico = estadisticas.diagnostico || null
  const planEstudio = diagnostico?.plan_estudio || []
  const perfilVelocidad = diagnostico?.perfil_velocidad || null
  const dominioTemas = diagnostico?.dominio_temas || []
  const erroresDetallados = diagnostico?.errores_detallados || null
  const cronicos = erroresDetallados?.cronicos || []
  const superados = erroresDetallados?.superados || []
  const mejorRacha = diagnostico?.mejor_racha ?? null

  return (
    planEstudio.length > 0 ||
    Boolean(perfilVelocidad && (perfilVelocidad.perfil !== 'sin_datos' || (mejorRacha != null && mejorRacha > 0))) ||
    dominioTemas.length > 0 ||
    cronicos.length > 0 ||
    superados.length > 0 ||
    errores.length > 0
  )
}

export function ProgresoResumen({ estadisticas }) {
  const rootRef = useRef(null)
  const perfil = estadisticas?.perfil || {}
  const totalIntentos = estadisticas?.total_intentos ?? 0
  const promedio =
    totalIntentos > 0 && estadisticas?.promedio != null ? Number(estadisticas.promedio).toFixed(1) : '--'
  const deltaReciente =
    totalIntentos >= 2 &&
    typeof estadisticas?.cambio_reciente === 'number' &&
    !Number.isNaN(estadisticas.cambio_reciente)
      ? Math.round(estadisticas.cambio_reciente * 10) / 10
      : undefined
  const insignias = Array.isArray(estadisticas?.insignias) ? estadisticas.insignias : []
  const insigniasKey = insignias.join('|')
  const mejorRacha = estadisticas?.diagnostico?.mejor_racha ?? null

  useAnimeScope(
    rootRef,
    () => {
      if (!estadisticas) return
      const root = rootRef.current
      if (!root) return

      const kpis = root.querySelectorAll('[data-kpi-tile]')
      if (kpis.length) {
        animate(kpis, {
          opacity: [0, 1],
          translateY: [10, 0],
          delay: stagger(45),
          duration: DURATION.normal,
          ease: EASE.out,
          onComplete: utils.cleanInlineStyles,
        })
      }
    },
    [Boolean(estadisticas)]
  )

  useAnimeScope(
    rootRef,
    () => {
      if (!estadisticas || !insigniasKey) return
      const root = rootRef.current
      if (!root) return

      const badges = root.querySelectorAll('[data-badge-pop]')
      if (badges.length) {
        animate(badges, {
          opacity: [0, 1],
          scale: [0.82, 1],
          delay: stagger(40, { start: 120 }),
          ease: EASE.springSnappy(),
          onComplete: utils.cleanInlineStyles,
        })
      }
    },
    [Boolean(estadisticas), insigniasKey]
  )

  if (!estadisticas) return null

  return (
    <div ref={rootRef} className="flex flex-col gap-4">
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
        <StatTile label="Puntos totales" value={perfil.puntos_totales ?? 0} />
        <StatTile label="Racha" value={plural(perfil.racha_dias ?? 0, 'día', 'días')} />
        <StatTile label="Nivel" value={etiquetaNivel(perfil.nivel_actual)} />
        <StatTile label="Promedio" value={promedio} delta={deltaReciente} />
      </div>

      <div className="flex flex-wrap items-center gap-x-5 gap-y-2 text-sm text-ink-muted">
        <span>
          Intentos: <span className="text-ink font-medium tnum">{totalIntentos}</span>
        </span>
        <span className="inline-flex items-center gap-1.5">
          Tendencia:
          <Badge tone={tonoTendencia(estadisticas.tendencia)}>{etiquetaTendencia(estadisticas.tendencia)}</Badge>
        </span>
        {mejorRacha != null && mejorRacha > 0 && (
          <span className="inline-flex items-center gap-1.5">
            <Flame size={14} className="text-clay-500" aria-hidden="true" />
            Mejor racha: <span className="text-ink font-medium tnum">{plural(mejorRacha, 'día', 'días')}</span>
          </span>
        )}
        <span className="inline-flex items-center gap-1.5">
          <Award size={14} className="text-ochre-600" aria-hidden="true" />
          Logros:{' '}
          <span className="text-ink font-medium tnum">
            {plural(estadisticas.logros_desbloqueados ?? insignias.length, 'insignia', 'insignias')}
          </span>
        </span>
      </div>

      {insignias.length > 0 && (
        <div className="flex flex-wrap items-center gap-1.5 text-xs text-ink-muted">
          <span>Insignias desbloqueadas:</span>
          {insignias.map((slug) => (
            <span key={slug} data-badge-pop="" className="inline-flex">
              <Badge tone="warning">{etiquetaInsignia(slug)}</Badge>
            </span>
          ))}
        </div>
      )}
    </div>
  )
}

export function ProgresoDiagnostico({ estadisticas }) {
  const rootRef = useRef(null)
  const hayContenido = tieneDiagnosticoEstudiante(estadisticas)

  useAnimeScope(
    rootRef,
    () => {
      if (!hayContenido) return
      const root = rootRef.current
      if (!root) return

      const planCards = root.querySelectorAll('[data-plan-card]')
      if (planCards.length) {
        animate(planCards, {
          opacity: [0, 1],
          translateY: [12, 0],
          delay: stagger(55, { start: 80 }),
          duration: DURATION.normal,
          ease: EASE.out,
          onComplete: utils.cleanInlineStyles,
        })
      }

      const masteryBars = root.querySelectorAll('[data-mastery-bar]')
      if (masteryBars.length) {
        animate(masteryBars, {
          scaleX: [0, 1],
          delay: stagger(45, { start: 100 }),
          duration: DURATION.slow,
          ease: EASE.expo,
        })
      }
    },
    [estadisticas, hayContenido]
  )

  if (!hayContenido) return null

  const errores = estadisticas.errores_frecuentes || []
  const diagnostico = estadisticas.diagnostico || null
  const planEstudio = diagnostico?.plan_estudio || []
  const perfilVelocidad = diagnostico?.perfil_velocidad || null
  const dominioTemas = diagnostico?.dominio_temas || []
  const erroresDetallados = diagnostico?.errores_detallados || null
  const cronicos = erroresDetallados?.cronicos || []
  const superados = erroresDetallados?.superados || []
  const recuentoErrores = erroresDetallados?.recuento || {}
  const mejorRacha = diagnostico?.mejor_racha ?? null

  return (
    <div ref={rootRef} className="flex flex-col gap-5">
      {planEstudio.length > 0 && (
        <section className="rounded-lg border border-line bg-surface p-4 flex flex-col gap-3">
          <div className="flex items-center justify-between gap-2">
            <h3 className="text-sm font-semibold text-ink flex items-center gap-1.5">
              <Target size={15} className="text-moss-500 shrink-0" aria-hidden="true" />
              Plan de estudio recomendado
            </h3>
            <span className="text-xs text-ink-muted">Próximos pasos priorizados</span>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
            {planEstudio.map((paso, idx) => (
              <div
                key={`${paso.tema}-${idx}`}
                data-plan-card=""
                className="rounded-lg border border-line bg-paper/50 p-3.5 flex flex-col gap-2"
              >
                <div className="flex flex-wrap items-center justify-between gap-1.5">
                  <Badge tone={tonoSeveridad(paso.prioridad)}>Prioridad {etiquetaSeveridad(paso.prioridad)}</Badge>
                  {paso.materia && <span className="text-[11px] text-ink-muted">{paso.materia}</span>}
                </div>
                <p className="text-sm font-semibold text-ink">{paso.titulo}</p>
                {paso.motivo && <p className="text-xs text-ink-muted">{paso.motivo}</p>}
                {paso.accion && (
                  <p className="text-xs text-moss-800 bg-moss-50/70 border border-moss-200/80 rounded-md px-2.5 py-2 mt-auto">
                    {paso.accion}
                  </p>
                )}
              </div>
            ))}
          </div>
        </section>
      )}

      {perfilVelocidad && (perfilVelocidad.perfil !== 'sin_datos' || (mejorRacha != null && mejorRacha > 0)) && (
        <section className="rounded-lg border border-line bg-paper/60 p-4 flex flex-col gap-2.5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap items-center gap-2">
              <h3 className="text-sm font-semibold text-ink flex items-center gap-1.5">
                <Gauge size={15} className="text-moss-500 shrink-0" aria-hidden="true" />
                Ritmo y precisión
              </h3>
              <Badge tone={tonoPerfilVelocidad(perfilVelocidad.perfil)}>
                {perfilVelocidad.etiqueta || etiquetaPerfilVelocidad(perfilVelocidad.perfil)}
              </Badge>
            </div>
            <div className="flex flex-wrap items-center gap-3 text-xs text-ink-muted tnum">
              {perfilVelocidad.tiempo_promedio_s != null && (
                <span className="inline-flex items-center gap-1">
                  <Clock size={12} className="text-ink-faint" aria-hidden="true" />
                  {perfilVelocidad.tiempo_promedio_s}s prom.
                </span>
              )}
              {mejorRacha != null && mejorRacha > 0 && (
                <span className="inline-flex items-center gap-1">
                  <Flame size={12} className="text-clay-500" aria-hidden="true" />
                  Mejor racha: {plural(mejorRacha, 'día', 'días')}
                </span>
              )}
            </div>
          </div>
          {perfilVelocidad.descripcion && <p className="text-xs text-ink">{perfilVelocidad.descripcion}</p>}
          {perfilVelocidad.recomendacion && (
            <p className="text-xs text-ink-muted">{perfilVelocidad.recomendacion}</p>
          )}
        </section>
      )}

      {dominioTemas.length > 0 && (
        <section className="rounded-lg border border-line bg-surface p-4 flex flex-col gap-3">
          <div className="flex items-baseline justify-between gap-2">
            <h3 className="text-sm font-semibold text-ink">Dominio por tema</h3>
            <span className="text-xs text-ink-muted">Temas más débiles primero</span>
          </div>
          <div className="flex flex-col gap-2.5">
            {dominioTemas.map((t, idx) => {
              const barraColor =
                t.estado === 'dominado' ? 'bg-moss-500' : t.estado === 'en_proceso' ? 'bg-ochre' : 'bg-danger'
              const mostrarMateria = t.materia && t.materia.toLowerCase() !== (t.tema || '').toLowerCase()
              return (
                <div key={`${t.materia}-${t.tema}-${idx}`} className="flex flex-col gap-1.5">
                  <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                    <div className="flex flex-wrap items-center gap-2 min-w-0">
                      <span className="font-medium text-ink">{t.tema}</span>
                      {mostrarMateria && <span className="text-ink-muted">· {t.materia}</span>}
                      <Badge tone={tonoEstadoTema(t.estado)}>{etiquetaEstadoTema(t.estado)}</Badge>
                    </div>
                    <span className="text-ink-muted tnum">
                      {plural(t.intentos, 'intento', 'intentos')} ·{' '}
                      <span className="font-semibold text-ink">{Math.round(t.promedio)}%</span>
                    </span>
                  </div>
                  <div className="h-2 w-full rounded-full bg-line overflow-hidden" aria-hidden="true">
                    <div
                      data-mastery-bar=""
                      className={`h-full rounded-full ${barraColor}`}
                      style={{
                        width: `${Math.max(4, Math.min(100, Number(t.promedio) || 0))}%`,
                        transformOrigin: 'left',
                      }}
                    />
                  </div>
                </div>
              )
            })}
          </div>
        </section>
      )}

      {(cronicos.length > 0 || superados.length > 0 || errores.length > 0) && (
        <div className="flex flex-col gap-2.5">
          {cronicos.length > 0 ? (
            <div className="flex flex-wrap items-center gap-1.5 text-xs text-ink-muted">
              <span className="font-medium text-ink">Errores crónicos:</span>
              {cronicos.map((item) => (
                <Badge key={item} tone="danger" className="tnum">
                  {item}
                  {recuentoErrores[item] ? ` (${recuentoErrores[item]})` : ''}
                </Badge>
              ))}
            </div>
          ) : (
            errores.length > 0 && (
              <div className="flex flex-wrap items-center gap-1.5 text-xs text-ink-muted">
                <span className="font-medium text-ink">Errores frecuentes:</span>
                {errores.map((item) => (
                  <Badge key={item} tone="clay">
                    {item}
                  </Badge>
                ))}
              </div>
            )
          )}

          {superados.length > 0 && (
            <div className="flex flex-wrap items-center gap-1.5 text-xs text-ink-muted">
              <span className="font-medium text-ink">Errores superados:</span>
              {superados.map((item) => (
                <Badge key={item} tone="moss">
                  <CheckCircle2 size={12} aria-hidden="true" />
                  {item}
                </Badge>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  )
}

export function ProgresoHistorial({ estadisticas }) {
  if (!estadisticas) return null
  const intentos = estadisticas.ultimos_intentos || []

  return (
    <div className="flex flex-col gap-5">
      {intentos.length >= 2 && <GraficoEvolucion intentos={intentos} />}

      <section className="flex flex-col gap-2">
        <h3 className="text-base font-semibold text-ink">Últimos intentos</h3>
        {intentos.length === 0 ? (
          <EmptyState>Todavía no hay intentos registrados.</EmptyState>
        ) : (
          <Table>
            <THead>
              <Th>Fecha</Th>
              <Th>Tema</Th>
              <Th>Origen</Th>
              <Th align="right">Puntaje</Th>
              <Th align="right">Tiempo (s)</Th>
            </THead>
            <TBody>
              {intentos.map((intento, index) => (
                <Tr key={`${intento.fecha || ''}-${index}`}>
                  <Td numeric>{formatearFecha(intento.fecha)}</Td>
                  <Td>{intento.tema || '--'}</Td>
                  <Td>
                    <Badge tone={intento.origen === 'juego_en_vivo' ? 'moss' : 'neutral'}>
                      {etiquetaOrigen(intento.origen)}
                    </Badge>
                  </Td>
                  <Td align="right" numeric className="font-medium">
                    {intento.puntaje != null ? Number(intento.puntaje).toFixed(0) : '--'}
                  </Td>
                  <Td align="right" numeric>
                    {intento.tiempo != null ? intento.tiempo : '--'}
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

// Progreso de un estudiante: lo propio (sin studentId) o el de otro (docente/admin, con studentId).
// `recarga` cambia cuando el caller quiere forzar una nueva lectura.
export default function ProgresoPanel({ sesion, onSesionExpirada, studentId, recarga = 0 }) {
  const { estadisticas, error } = useEstadisticasEstudiante({ sesion, onSesionExpirada, studentId, recarga })

  if (error) return <Notice tone="danger">{error}</Notice>
  if (!estadisticas) return <Spinner label="Cargando progreso..." />

  return (
    <div className="flex flex-col gap-5">
      <ProgresoResumen estadisticas={estadisticas} />
      <ProgresoDiagnostico estadisticas={estadisticas} />
      <ProgresoHistorial estadisticas={estadisticas} />
    </div>
  )
}

function GraficoEvolucion({ intentos }) {
  const svgRef = useRef(null)
  const lineRef = useRef(null)
  const areaRef = useRef(null)
  const thresholdRef = useRef(null)

  // Backend entrega los más recientes primero; invertir para orden cronológico (izquierda -> derecha).
  const serie = [...intentos].reverse()
  const width = 560
  const height = 170
  const padL = 36
  const padR = 24
  const padT = 22
  const padB = 34
  const innerW = width - padL - padR
  const innerH = height - padT - padB

  const puntos = serie.map((item, idx) => {
    const score = Math.max(0, Math.min(100, Number(item.puntaje) || 0))
    const x = serie.length === 1 ? padL + innerW / 2 : padL + (idx / (serie.length - 1)) * innerW
    const y = padT + ((100 - score) / 100) * innerH
    return {
      x,
      y,
      score,
      tema: item.tema || `Intento ${idx + 1}`,
      fecha: formatearFecha(item.fecha),
    }
  })

  const lineaPath = puntos.map((p, i) => `${i === 0 ? 'M' : 'L'} ${p.x.toFixed(1)} ${p.y.toFixed(1)}`).join(' ')
  const areaPath = `${lineaPath} L ${puntos[puntos.length - 1].x.toFixed(1)} ${(padT + innerH).toFixed(1)} L ${puntos[0].x.toFixed(1)} ${(padT + innerH).toFixed(1)} Z`
  const y60 = padT + ((100 - 60) / 100) * innerH

  useLayoutEffect(() => {
    const svgEl = svgRef.current
    const lineEl = lineRef.current
    if (!svgEl || !lineEl || prefersReducedMotion()) return undefined

    const areaEl = areaRef.current
    const thresholdEl = thresholdRef.current
    const circles = svgEl.querySelectorAll('[data-chart-dot]')
    const labels = svgEl.querySelectorAll('[data-chart-label]')

    const drawable = svg.createDrawable(lineEl, 0, 0)
    const tl = createTimeline({ defaults: { ease: EASE.out } })

    if (thresholdEl) {
      tl.add(thresholdEl, { opacity: [0, 1], duration: 260 }, 0)
    }

    tl.add(
      drawable,
      {
        draw: ['0 0', '0 1'],
        duration: DURATION.chartDraw,
        ease: EASE.expo,
      },
      60
    )

    if (areaEl) {
      tl.add(areaEl, { opacity: [0, 1], duration: 420 }, 240)
    }

    if (circles.length) {
      tl.add(
        circles,
        {
          scale: [0, 1],
          opacity: [0, 1],
          delay: stagger(45),
          ease: EASE.springSnappy(),
        },
        260
      )
    }

    if (labels.length) {
      tl.add(
        labels,
        {
          opacity: [0, 1],
          translateY: [4, 0],
          delay: stagger(45),
          duration: 260,
        },
        320
      )
    }

    return () => {
      try {
        tl.revert()
      } catch {
        // ignore
      }
      lineEl.removeAttribute('pathLength')
      lineEl.removeAttribute('stroke-dasharray')
      lineEl.removeAttribute('stroke-dashoffset')
      lineEl.removeAttribute('draw')
      lineEl.style.strokeLinecap = ''
    }
  }, [lineaPath])

  return (
    <section className="border border-line rounded-lg bg-paper/60 p-4 flex flex-col gap-2">
      <div className="flex items-center justify-between gap-2">
        <h3 className="text-sm font-semibold text-ink flex items-center gap-1.5">
          <TrendingUp size={15} className="text-moss-500" aria-hidden="true" />
          Evolución de puntajes
        </h3>
        <span className="text-xs text-ink-muted">Últimos {serie.length} intentos · meta 60 pts</span>
      </div>
      <div className="w-full overflow-x-auto">
        <svg
          ref={svgRef}
          viewBox={`0 0 ${width} ${height}`}
          role="img"
          aria-label={`Gráfico de evolución de puntajes de los últimos ${serie.length} intentos`}
          className="w-full h-auto min-w-[320px] max-h-[190px]"
        >
          {[0, 60, 100].map((marca) => {
            const y = padT + ((100 - marca) / 100) * innerH
            const esUmbral = marca === 60
            return (
              <g key={marca} ref={esUmbral ? thresholdRef : undefined}>
                <line
                  x1={padL}
                  y1={y}
                  x2={width - padR}
                  y2={y}
                  stroke={esUmbral ? '#C9A227' : '#E7E3DA'}
                  strokeDasharray={esUmbral ? '4 4' : undefined}
                  strokeWidth={esUmbral ? 1.25 : 1}
                />
                <text
                  x={padL - 8}
                  y={y + 3.5}
                  textAnchor="end"
                  className="fill-ink-faint text-[10px]"
                  style={{ fontVariantNumeric: 'tabular-nums' }}
                >
                  {marca}
                </text>
              </g>
            )
          })}

          <path ref={areaRef} d={areaPath} fill="#3D6B52" fillOpacity="0.10" />
          <path ref={lineRef} d={lineaPath} fill="none" stroke="#3D6B52" strokeWidth="2.25" strokeLinecap="round" strokeLinejoin="round" />

          {puntos.map((p, idx) => {
            const enRiesgo = p.score < 60
            return (
              <g key={idx}>
                <title>{`${p.tema} · ${p.score} pts (${p.fecha})`}</title>
                <circle
                  data-chart-dot=""
                  cx={p.x}
                  cy={p.y}
                  r="4.5"
                  fill={enRiesgo ? '#B4443A' : '#3D6B52'}
                  stroke="#FFFFFF"
                  strokeWidth="2"
                  style={{ transformBox: 'fill-box', transformOrigin: 'center' }}
                />
                <text
                  data-chart-label=""
                  x={p.x}
                  y={Math.max(12, p.y - 9)}
                  textAnchor="middle"
                  className={`text-[11px] font-medium ${enRiesgo ? 'fill-danger' : 'fill-ink'}`}
                  style={{ fontVariantNumeric: 'tabular-nums' }}
                >
                  {Math.round(p.score)}
                </text>
                <text
                  x={p.x}
                  y={height - 10}
                  textAnchor="middle"
                  className="fill-ink-muted text-[10px]"
                >
                  {`#${idx + 1}`}
                </text>
              </g>
            )
          })}
          <text x={width - padR} y={y60 - 5} textAnchor="end" className="fill-ochre-600 text-[9.5px] font-medium">
            Mínimo (60)
          </text>
        </svg>
      </div>
    </section>
  )
}

import { useEffect, useMemo, useRef, useState } from 'react'
import {
  AlertTriangle,
  BarChart3,
  ChevronDown,
  ChevronRight,
  Compass,
  KeyRound,
  Lightbulb,
  Users,
  X,
} from 'lucide-react'
import { enviarJson, pedirJson } from '../api.js'
import {
  etiquetaEstadoTema,
  etiquetaNivel,
  etiquetaPerfilVelocidad,
  etiquetaSeveridad,
  etiquetaTendencia,
  plural,
  tonoEstadoTema,
  tonoNivel,
  tonoPerfilVelocidad,
  tonoSeveridad,
  tonoTendencia,
} from '../formatters.js'
import {
  animate,
  DURATION,
  EASE,
  stagger,
  useAnimeScope,
  useEntrance,
  useStagger,
  utils,
} from '../motion.js'
import Spinner from './Spinner.jsx'
import StatTile from './StatTile.jsx'
import SubNav, { SubNavPanel } from './SubNav.jsx'
import ProgresoPanel from './ProgresoPanel.jsx'
import CursoSelect, { useCursoFiltro } from './CursoSelect.jsx'
import {
  Badge,
  Button,
  Card,
  CopyButton,
  EmptyState,
  Notice,
  SearchInput,
  Select,
  Table,
  THead,
  Th,
  TBody,
  Tr,
  Td,
} from './ui'

const UMBRALES = [50, 60, 70, 80]

export default function DocenteTab({ sesion, onSesionExpirada }) {
  const [resumen, setResumen] = useState(null)
  const [alertas, setAlertas] = useState(null)
  const [registrados, setRegistrados] = useState(null)
  const [cargando, setCargando] = useState(true)
  const [error, setError] = useState('')
  const [busqueda, setBusqueda] = useState('')
  const [umbral, setUmbral] = useState(60)
  const [seccionActiva, setSeccionActiva] = useState('resumen')
  const [seleccionado, setSeleccionado] = useState(null)
  const [mostrarSinActividad, setMostrarSinActividad] = useState(false)
  const [confirmaReset, setConfirmaReset] = useState(false)
  const [reseteando, setReseteando] = useState(false)
  const [claveTemporal, setClaveTemporal] = useState(null)
  const [resetError, setResetError] = useState('')
  const progresoRef = useRef(null)
  const pendingScrollRef = useRef(false)
  const kpiRef = useRef(null)
  const alertasListRef = useRef(null)
  const sinActividadRef = useRef(null)
  const { cursos, cursoId, setCursoId } = useCursoFiltro(sesion, onSesionExpirada)

  useEffect(() => {
    let cancelado = false
    const qCurso = cursoId ? `curso_id=${encodeURIComponent(cursoId)}` : ''
    const qBase = qCurso ? `?${qCurso}` : ''
    const qAlertas = `?umbral_promedio=${encodeURIComponent(umbral)}${qCurso ? `&${qCurso}` : ''}`
    setCargando(true)
    setError('')
    Promise.all([
      pedirJson(`/docente/resumen-curso${qBase}`, sesion, onSesionExpirada, 'No se pudo cargar el resumen del curso.'),
      pedirJson(`/docente/alertas${qAlertas}`, sesion, onSesionExpirada, 'No se pudieron cargar las alertas.'),
      pedirJson(`/docente/estudiantes${qBase}`, sesion, onSesionExpirada, 'No se pudieron cargar los estudiantes.'),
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
      .finally(() => {
        if (!cancelado) setCargando(false)
      })
    return () => {
      cancelado = true
    }
  }, [sesion, onSesionExpirada, cursoId, umbral])

  // Unificar estudiantes registrados + analítica del resumen del curso por student_id.
  const estudiantesUnificados = useMemo(() => {
    if (!registrados && !resumen) return []
    const mapaResumen = new Map((resumen?.estudiantes || []).map((r) => [r.student_id, r]))
    const vistos = new Set()
    const filas = []

    for (const reg of registrados || []) {
      vistos.add(reg.student_id)
      const r = mapaResumen.get(reg.student_id)
      filas.push({
        student_id: reg.student_id,
        nombre: reg.nombre || r?.nombre || reg.usuario,
        usuario: reg.usuario || null,
        cedula: reg.cedula || null,
        intentos: reg.intentos ?? 0,
        promedio: reg.intentos > 0 ? Number(r?.promedio ?? reg.promedio ?? 0) : null,
        nivel_actual: r?.nivel_actual || 'principiante',
        tendencia: r?.tendencia || 'inicial',
        racha_dias: r?.racha_dias ?? 0,
        errores_frecuentes: r?.errores_frecuentes || [],
      })
    }

    for (const r of resumen?.estudiantes || []) {
      if (vistos.has(r.student_id)) continue
      const intentos = r.intentos ?? 0
      filas.push({
        student_id: r.student_id,
        nombre: r.nombre || 'Estudiante',
        usuario: null,
        cedula: null,
        intentos,
        promedio: intentos > 0 && r.promedio != null ? Number(r.promedio) : null,
        nivel_actual: r.nivel_actual || 'principiante',
        tendencia: r.tendencia || 'inicial',
        racha_dias: r.racha_dias ?? 0,
        errores_frecuentes: r.errores_frecuentes || [],
      })
    }

    return filas.sort((a, b) => (a.nombre || '').localeCompare(b.nombre || '', 'es'))
  }, [registrados, resumen])

  const mapaEstudiantes = useMemo(
    () => new Map(estudiantesUnificados.map((e) => [e.student_id, e])),
    [estudiantesUnificados]
  )

  function seleccionarEstudiante(est) {
    const completo = mapaEstudiantes.get(est.student_id) || est
    const mismoEnEstudiantes = seccionActiva === 'estudiantes' && seleccionado?.student_id === completo.student_id
    setSeleccionado(completo)
    setConfirmaReset(false)
    setClaveTemporal(null)
    setResetError('')
    if (mismoEnEstudiantes) {
      requestAnimationFrame(() => {
        progresoRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' })
      })
      return
    }
    pendingScrollRef.current = true
    setSeccionActiva('estudiantes')
  }

  useEffect(() => {
    if (!pendingScrollRef.current || seccionActiva !== 'estudiantes' || !seleccionado) return undefined
    pendingScrollRef.current = false
    const frameId = requestAnimationFrame(() => {
      progresoRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' })
    })
    return () => cancelAnimationFrame(frameId)
  }, [seccionActiva, seleccionado?.student_id])

  async function restablecerClave() {
    if (!seleccionado) return
    setReseteando(true)
    setResetError('')
    try {
      const data = await enviarJson(
        'POST',
        `/docente/estudiantes/${encodeURIComponent(seleccionado.student_id)}/reset-password`,
        undefined,
        sesion,
        onSesionExpirada,
        'No se pudo restablecer la contraseña.'
      )
      setConfirmaReset(false)
      setClaveTemporal({
        nombre: seleccionado.nombre,
        usuario: data?.usuario || seleccionado.usuario,
        password_temporal: data?.password_temporal || '',
      })
    } catch (err) {
      setResetError(err.message)
    } finally {
      setReseteando(false)
    }
  }

  const conDatos = resumen && alertas && registrados
  const diagnosticoCurso = resumen?.diagnostico_curso || null
  const participacion = diagnosticoCurso?.participacion || null
  const hayIntentos = (diagnosticoCurso?.estudiantes_evaluados ?? 0) > 0 || estudiantesUnificados.some((e) => e.intentos > 0)
  const promedioCursoTexto =
    hayIntentos && resumen?.promedio_curso != null ? Number(resumen.promedio_curso).toFixed(1) : '--'
  const sinActividad = alertas?.estudiantes_sin_actividad || []
  const severidad = alertas?.resumen_severidad || null
  const tieneRendimiento = estudiantesUnificados.some((e) => e.promedio != null)
  const tieneDiagnostico = Boolean(
    diagnosticoCurso &&
      ((diagnosticoCurso.recomendaciones_docente || []).length > 0 ||
        (diagnosticoCurso.dominio_temas || []).length > 0 ||
        (diagnosticoCurso.grupos_refuerzo || []).length > 0)
  )

  const secciones = useMemo(
    () => [
      { id: 'resumen', label: 'Resumen y diagnóstico' },
      {
        id: 'alertas',
        label: 'Alertas',
        badge: alertas?.total_alertas ?? 0,
        badgeTone: severidad?.alta > 0 ? 'danger' : (alertas?.total_alertas ?? 0) > 0 ? 'warning' : 'neutral',
      },
      {
        id: 'estudiantes',
        label: 'Estudiantes',
        badge: estudiantesUnificados.length,
        badgeTone: 'neutral',
      },
    ],
    [alertas?.total_alertas, severidad?.alta, estudiantesUnificados.length]
  )

  useStagger(
    kpiRef,
    '[data-kpi-tile]',
    { y: 10, step: 50, duration: DURATION.normal, ease: EASE.out, enabled: Boolean(conDatos) },
    [Boolean(conDatos), cursoId]
  )

  useStagger(
    alertasListRef,
    '[data-alerta-card]',
    {
      y: 10,
      step: 45,
      duration: DURATION.normal,
      ease: EASE.out,
      enabled: Boolean(conDatos) && seccionActiva === 'alertas',
    },
    [alertas, seccionActiva]
  )

  useEntrance(
    progresoRef,
    {
      y: 12,
      duration: DURATION.normal,
      ease: EASE.out,
      enabled: Boolean(seleccionado) && seccionActiva === 'estudiantes',
    },
    [seleccionado?.student_id, seccionActiva]
  )

  useEntrance(
    sinActividadRef,
    { y: 6, duration: DURATION.fast, ease: EASE.out, enabled: mostrarSinActividad && seccionActiva === 'alertas' },
    [mostrarSinActividad, seccionActiva]
  )

  const texto = busqueda.trim().toLowerCase()
  const filtrados = estudiantesUnificados.filter(
    (e) =>
      !texto ||
      (e.nombre || '').toLowerCase().includes(texto) ||
      (e.usuario || '').toLowerCase().includes(texto) ||
      (e.cedula || '').toLowerCase().includes(texto)
  )

  return (
    <div className="flex flex-col gap-8">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <CursoSelect
          cursos={cursos}
          value={cursoId}
          onChange={(v) => {
            setCursoId(v)
            setSeleccionado(null)
          }}
          className="max-w-xs w-full"
        />
        {cargando && conDatos && <Spinner label="Actualizando datos..." />}
      </div>

      {error && <Notice tone="danger">{error}</Notice>}
      {!conDatos && !error && <Spinner label="Cargando panel..." />}

      {conDatos && (
        <>
          <div className="flex flex-col gap-3">
            <div ref={kpiRef} className="grid grid-cols-1 sm:grid-cols-3 gap-3">
              <StatTile label="Estudiantes" value={estudiantesUnificados.length} />
              <StatTile label="Promedio del curso" value={promedioCursoTexto} />
              <StatTile label="Necesitan atención" value={alertas.total_alertas} />
            </div>

            {participacion && (
              <div className="flex flex-wrap items-center gap-2 text-xs text-ink-muted">
                <span className="font-medium text-ink mr-1">Participación:</span>
                <Badge tone="moss" className="tnum">
                  Evaluados: {participacion.evaluados}
                </Badge>
                <Badge tone="neutral" className="tnum">
                  Sin intentos: {participacion.sin_intentos}
                </Badge>
                <Badge tone="moss" className="tnum">
                  Activos 7d: {participacion.activos_7d}
                </Badge>
                <Badge tone={participacion.inactivos_7d > 0 ? 'warning' : 'neutral'} className="tnum">
                  Inactivos: {participacion.inactivos_7d}
                </Badge>
              </div>
            )}
          </div>

          <SubNav secciones={secciones} activa={seccionActiva} onChange={setSeccionActiva} />

          <SubNavPanel key={seccionActiva}>
            {seccionActiva === 'resumen' && (
              <>
                {!tieneRendimiento && !tieneDiagnostico ? (
                  <Card
                    title="Resumen y diagnóstico"
                    icon={BarChart3}
                    description="Distribución de desempeño, dominio por tema y grupos sugeridos de refuerzo."
                  >
                    <EmptyState title="Aún no hay intentos evaluados">
                      {cursoId
                        ? 'Cuando los estudiantes de este curso completen partidas en vivo o registren intentos, verás aquí el análisis de rendimiento y diagnóstico pedagógico.'
                        : 'Cuando los estudiantes completen partidas en vivo o registren intentos, verás aquí el análisis de rendimiento y diagnóstico pedagógico.'}
                    </EmptyState>
                  </Card>
                ) : (
                  <>
                    <RendimientoCurso estudiantes={estudiantesUnificados} />

                    {diagnosticoCurso && (
                      <DiagnosticoCurso
                        diagnostico={diagnosticoCurso}
                        onSeleccionarEstudiante={seleccionarEstudiante}
                      />
                    )}
                  </>
                )}
              </>
            )}

            {seccionActiva === 'alertas' && (
              <Card
                title="Alertas prioritarias"
                icon={AlertTriangle}
                description="Estudiantes con riesgo académico evaluado por promedio, tendencia, errores crónicos y ritmo de respuesta."
                actions={
                  <div className="flex flex-wrap items-center gap-2">
                    {severidad && alertas.total_alertas > 0 && (
                      <div className="flex items-center gap-1.5 mr-1">
                        {severidad.alta > 0 && (
                          <Badge tone="danger" className="tnum">
                            {severidad.alta} alta
                          </Badge>
                        )}
                        {severidad.media > 0 && (
                          <Badge tone="warning" className="tnum">
                            {severidad.media} media
                          </Badge>
                        )}
                        {severidad.baja > 0 && (
                          <Badge tone="neutral" className="tnum">
                            {severidad.baja} baja
                          </Badge>
                        )}
                      </div>
                    )}
                    <label htmlFor="umbral-alertas" className="text-xs font-medium text-ink-muted whitespace-nowrap">
                      Umbral:
                    </label>
                    <Select
                      id="umbral-alertas"
                      fullWidth={false}
                      value={umbral}
                      onChange={(e) => setUmbral(Number(e.target.value))}
                      className="py-1.5 text-xs"
                    >
                      {UMBRALES.map((u) => (
                        <option key={u} value={u}>
                          Menor a {u}
                        </option>
                      ))}
                    </Select>
                  </div>
                }
              >
                {!alertas.estudiantes_en_riesgo || alertas.estudiantes_en_riesgo.length === 0 ? (
                  <EmptyState title="Sin estudiantes en riesgo académico">
                    Ningún estudiante evaluado está por debajo de {umbral} puntos ni presenta señales de riesgo activo.
                  </EmptyState>
                ) : (
                  <div ref={alertasListRef} className="flex flex-col gap-3">
                    {alertas.estudiantes_en_riesgo.map((est) => {
                      const info = mapaEstudiantes.get(est.student_id)
                      const perfilVel = est.perfil_velocidad?.perfil
                      const mostrarPerfilVel = perfilVel && perfilVel !== 'sin_datos' && perfilVel !== 'equilibrado'
                      const bordeSev =
                        est.severidad === 'alta'
                          ? 'border-danger/35 bg-danger-50/40'
                          : est.severidad === 'media'
                            ? 'border-ochre/45 bg-ochre-50/40'
                            : 'border-line bg-paper/50'
                      return (
                        <div key={est.student_id} data-alerta-card="" className={`rounded-lg border p-4 flex flex-col gap-3 ${bordeSev}`}>
                          <div className="flex flex-wrap items-start justify-between gap-3">
                            <div className="flex flex-col gap-1 min-w-0">
                              <div className="flex flex-wrap items-center gap-2">
                                <button
                                  type="button"
                                  onClick={() => seleccionarEstudiante(est)}
                                  className="font-semibold text-ink hover:text-moss-700 text-left underline-offset-2 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-moss-300 rounded-sm"
                                >
                                  {est.nombre || info?.nombre || 'Estudiante'}
                                </button>
                                {(est.usuario || info?.usuario) && (
                                  <span className="text-xs text-ink-muted">@{est.usuario || info.usuario}</span>
                                )}
                                <Badge tone={tonoSeveridad(est.severidad)}>
                                  Severidad {etiquetaSeveridad(est.severidad)}
                                </Badge>
                                <Badge tone={tonoTendencia(est.tendencia)}>{etiquetaTendencia(est.tendencia)}</Badge>
                                {mostrarPerfilVel && (
                                  <Badge tone={tonoPerfilVelocidad(perfilVel)}>
                                    {etiquetaPerfilVelocidad(perfilVel)}
                                  </Badge>
                                )}
                              </div>
                              <p className="text-xs text-ink-muted tnum">
                                Promedio:{' '}
                                <span className="font-semibold text-ink">
                                  {est.promedio != null ? Number(est.promedio).toFixed(1) : '--'}
                                </span>{' '}
                                · Nivel: {etiquetaNivel(est.nivel_actual)} · {plural(est.intentos ?? 0, 'intento', 'intentos')}
                              </p>
                            </div>

                            <Button variant="secondary" size="sm" onClick={() => seleccionarEstudiante(est)}>
                              Ver progreso
                            </Button>
                          </div>

                          {est.motivos && est.motivos.length > 0 && (
                            <ul className="list-disc list-inside text-xs text-ink space-y-0.5">
                              {est.motivos.map((motivo, idx) => (
                                <li key={idx}>{motivo}</li>
                              ))}
                            </ul>
                          )}

                          {est.accion_sugerida && (
                            <div className="rounded-md border border-line bg-surface px-3 py-2 text-xs text-ink flex items-start gap-2">
                              <Lightbulb size={14} className="text-moss-600 shrink-0 mt-0.5" aria-hidden="true" />
                              <p>
                                <span className="font-semibold text-moss-700">Acción sugerida: </span>
                                {est.accion_sugerida}
                              </p>
                            </div>
                          )}
                        </div>
                      )
                    })}
                  </div>
                )}

                {sinActividad.length > 0 && (
                  <div className="border-t border-line pt-4 flex flex-col gap-3">
                    <button
                      type="button"
                      aria-expanded={mostrarSinActividad}
                      onClick={() => setMostrarSinActividad((v) => !v)}
                      className="inline-flex items-center gap-2 text-sm font-medium text-ink-muted hover:text-ink w-fit rounded-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-moss-300"
                    >
                      {mostrarSinActividad ? <ChevronDown size={15} /> : <ChevronRight size={15} />}
                      <span>
                        {plural(sinActividad.length, 'estudiante sin intentos evaluados aún', 'estudiantes sin intentos evaluados aún')}
                      </span>
                      <Badge tone="neutral">Sin actividad</Badge>
                    </button>
                    {mostrarSinActividad && (
                      <div ref={sinActividadRef} className="rounded-lg border border-line bg-paper/60 p-3.5 flex flex-col gap-2.5">
                        <p className="text-xs text-ink-muted">
                          Estos estudiantes no se mezclan con el riesgo académico porque aún no registran intentos. Haz clic
                          para revisar su ficha.
                        </p>
                        <div className="flex flex-wrap gap-2">
                          {sinActividad.map((est) => {
                            const info = mapaEstudiantes.get(est.student_id)
                            return (
                              <button
                                key={est.student_id}
                                type="button"
                                onClick={() => seleccionarEstudiante(est)}
                                className="inline-flex items-center gap-1.5 rounded-md border border-line-strong bg-surface px-2.5 py-1 text-xs font-medium text-ink hover:border-moss-400 hover:text-moss-700 transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-moss-300"
                              >
                                <span>{est.nombre || info?.nombre || 'Estudiante'}</span>
                                {(est.usuario || info?.usuario) && (
                                  <span className="text-ink-faint">@{est.usuario || info.usuario}</span>
                                )}
                              </button>
                            )
                          })}
                        </div>
                      </div>
                    )}
                  </div>
                )}
              </Card>
            )}

            {seccionActiva === 'estudiantes' && (
              <>
                {seleccionado && (
                  <div ref={progresoRef} className="scroll-mt-6">
                    <Card
                      title={`Progreso de ${seleccionado.nombre}`}
                      description={seleccionado.usuario ? `@${seleccionado.usuario}` : undefined}
                      actions={
                        <div className="flex flex-wrap items-center gap-2">
                          {seleccionado.usuario &&
                            (confirmaReset ? (
                              <span className="inline-flex flex-wrap items-center gap-2">
                                <span className="text-xs text-ink-muted">¿Generar clave temporal?</span>
                                <Button variant="primary" size="sm" disabled={reseteando} onClick={restablecerClave}>
                                  {reseteando ? 'Generando...' : 'Sí, restablecer'}
                                </Button>
                                <Button variant="secondary" size="sm" disabled={reseteando} onClick={() => setConfirmaReset(false)}>
                                  Cancelar
                                </Button>
                              </span>
                            ) : (
                              <Button variant="secondary" size="sm" onClick={() => setConfirmaReset(true)}>
                                <KeyRound size={13} />
                                Restablecer clave
                              </Button>
                            ))}
                          <Button variant="ghost" size="sm" onClick={() => setSeleccionado(null)} aria-label="Cerrar detalle">
                            <X size={14} />
                            Cerrar
                          </Button>
                        </div>
                      }
                    >
                      {resetError && <Notice tone="danger">{resetError}</Notice>}
                      {claveTemporal && (
                        <div className="border border-ochre/40 bg-ochre-50 rounded-lg p-4 flex flex-col gap-2.5" role="status">
                          <p className="text-sm font-medium text-ink">
                            Contraseña temporal para {claveTemporal.nombre} (@{claveTemporal.usuario})
                          </p>
                          <div className="flex flex-wrap items-center gap-2">
                            <code className="font-mono text-sm font-semibold bg-surface border border-line rounded-md px-3 py-1.5 select-all">
                              {claveTemporal.password_temporal}
                            </code>
                            <CopyButton texto={claveTemporal.password_temporal} label="Copiar contraseña temporal" />
                          </div>
                          <p className="text-xs text-ink-muted">
                            Solo se muestra una vez. El estudiante deberá cambiarla al iniciar sesión.
                          </p>
                        </div>
                      )}
                      <ProgresoPanel sesion={sesion} onSesionExpirada={onSesionExpirada} studentId={seleccionado.student_id} />
                    </Card>
                  </div>
                )}

                <Card
                  title={`Estudiantes (${estudiantesUnificados.length})`}
                  description="Selecciona un estudiante para consultar su progreso individual o restablecer su contraseña."
                >
                  {estudiantesUnificados.length === 0 ? (
                    <EmptyState>
                      {cursoId ? 'Este curso aún no tiene estudiantes matriculados.' : 'Todavía no hay estudiantes registrados.'}
                    </EmptyState>
                  ) : (
                    <>
                      <SearchInput
                        value={busqueda}
                        onChange={setBusqueda}
                        ariaLabel="Buscar estudiante"
                        placeholder="Buscar por nombre, usuario o cédula..."
                        className="max-w-sm"
                      />
                      {filtrados.length === 0 ? (
                        <EmptyState>Sin coincidencias para «{busqueda.trim()}».</EmptyState>
                      ) : (
                        <Table>
                          <THead>
                            <Th>Estudiante</Th>
                            <Th>Nivel</Th>
                            <Th align="right">Intentos</Th>
                            <Th align="right">Promedio</Th>
                            <Th>Tendencia</Th>
                            <Th align="right">Racha</Th>
                            <Th />
                          </THead>
                          <TBody>
                            {filtrados.map((e) => (
                              <Tr key={e.student_id} className={seleccionado?.student_id === e.student_id ? 'bg-moss-50/60' : ''}>
                                <Td>
                                  <button
                                    type="button"
                                    onClick={() => seleccionarEstudiante(e)}
                                    className="font-medium text-ink hover:text-moss-700 text-left underline-offset-2 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-moss-300 rounded-sm"
                                  >
                                    {e.nombre}
                                  </button>
                                  {e.usuario && <span className="block text-xs text-ink-muted">@{e.usuario}</span>}
                                </Td>
                                <Td>
                                  <Badge tone={tonoNivel(e.nivel_actual)}>{etiquetaNivel(e.nivel_actual)}</Badge>
                                </Td>
                                <Td align="right" numeric>
                                  {e.intentos}
                                </Td>
                                <Td align="right" numeric className="font-medium">
                                  {e.promedio != null ? e.promedio.toFixed(1) : '--'}
                                </Td>
                                <Td>
                                  <Badge tone={tonoTendencia(e.tendencia)}>{etiquetaTendencia(e.tendencia)}</Badge>
                                </Td>
                                <Td align="right" numeric>
                                  {plural(e.racha_dias, 'día', 'días')}
                                </Td>
                                <Td align="right">
                                  <Button variant="secondary" size="sm" onClick={() => seleccionarEstudiante(e)}>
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
              </>
            )}
          </SubNavPanel>
        </>
      )}
    </div>
  )
}

function RendimientoCurso({ estudiantes }) {
  const rootRef = useRef(null)
  const evaluados = estudiantes.filter((e) => e.promedio != null)
  const sobresaliente = evaluados.filter((e) => e.promedio >= 85).length
  const satisfactorio = evaluados.filter((e) => e.promedio >= 60 && e.promedio < 85).length
  const enRiesgo = evaluados.filter((e) => e.promedio < 60).length
  const total = evaluados.length

  useAnimeScope(
    rootRef,
    () => {
      if (total === 0) return
      const root = rootRef.current
      if (!root) return
      const segs = root.querySelectorAll('[data-band-bar]')
      if (segs.length) {
        animate(segs, {
          scaleX: [0, 1],
          delay: stagger(70),
          duration: DURATION.slow,
          ease: EASE.expo,
        })
      }
      const cards = root.querySelectorAll('[data-band-card]')
      if (cards.length) {
        animate(cards, {
          opacity: [0, 1],
          translateY: [8, 0],
          delay: stagger(55, { start: 80 }),
          duration: DURATION.normal,
          ease: EASE.out,
          onComplete: utils.cleanInlineStyles,
        })
      }
    },
    [sobresaliente, satisfactorio, enRiesgo, total]
  )

  if (evaluados.length === 0) return null

  const conteoErrores = {}
  for (const e of estudiantes) {
    for (const err of e.errores_frecuentes || []) {
      conteoErrores[err] = (conteoErrores[err] || 0) + 1
    }
  }
  const topErrores = Object.entries(conteoErrores)
    .sort((a, b) => b[1] - a[1])
    .slice(0, 5)

  const bandas = [
    { label: 'Sobresaliente (≥ 85)', count: sobresaliente, color: 'bg-moss-500', text: 'text-moss-700' },
    { label: 'Satisfactorio (60 – 84)', count: satisfactorio, color: 'bg-ochre', text: 'text-ochre-700' },
    { label: 'En riesgo (< 60)', count: enRiesgo, color: 'bg-danger', text: 'text-danger-700' },
  ]

  return (
    <Card
      title="Rendimiento del curso"
      icon={BarChart3}
      description={`Distribución de desempeño entre ${plural(total, 'estudiante evaluado', 'estudiantes evaluados')}.`}
    >
      <div ref={rootRef} className="flex flex-col gap-4">
        <div className="h-3 w-full rounded-full overflow-hidden bg-line flex" aria-hidden="true">
          {bandas.map((b) =>
            b.count > 0 ? (
              <div
                key={b.label}
                data-band-bar=""
                className={`${b.color} h-full`}
                style={{ width: `${(b.count / total) * 100}%`, transformOrigin: 'left' }}
                title={`${b.label}: ${b.count}`}
              />
            ) : null
          )}
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
          {bandas.map((b) => {
            const pct = Math.round((b.count / total) * 100)
            return (
              <div
                key={b.label}
                data-band-card=""
                className="border border-line rounded-lg px-4 py-3 flex items-center justify-between gap-3 bg-paper/50"
              >
                <div className="flex items-center gap-2 min-w-0">
                  <span className={`w-2.5 h-2.5 rounded-full shrink-0 ${b.color}`} aria-hidden="true" />
                  <span className="text-xs font-medium text-ink truncate">{b.label}</span>
                </div>
                <div className="text-right shrink-0 tnum">
                  <span className={`text-sm font-semibold ${b.text}`}>{b.count}</span>
                  <span className="text-xs text-ink-muted ml-1">({pct}%)</span>
                </div>
              </div>
            )
          })}
        </div>

        {topErrores.length > 0 && (
          <div className="pt-2 border-t border-line flex flex-wrap items-center gap-2 text-xs text-ink-muted">
            <span className="font-medium text-ink">Temas con más errores frecuentes:</span>
            {topErrores.map(([tema, count]) => (
              <Badge key={tema} tone="clay">
                {tema} ({count})
              </Badge>
            ))}
          </div>
        )}
      </div>
    </Card>
  )
}

function DiagnosticoCurso({ diagnostico, onSeleccionarEstudiante }) {
  const rootRef = useRef(null)
  const recomendaciones = diagnostico.recomendaciones_docente || []
  const dominioTemas = diagnostico.dominio_temas || []
  const gruposRefuerzo = diagnostico.grupos_refuerzo || []

  useAnimeScope(
    rootRef,
    () => {
      const root = rootRef.current
      if (!root) return
      const bars = root.querySelectorAll('[data-diag-bar]')
      if (bars.length) {
        animate(bars, {
          scaleX: [0, 1],
          delay: stagger(45),
          duration: DURATION.slow,
          ease: EASE.expo,
        })
      }
      const grupos = root.querySelectorAll('[data-refuerzo-card]')
      if (grupos.length) {
        animate(grupos, {
          opacity: [0, 1],
          translateY: [10, 0],
          delay: stagger(55, { start: 80 }),
          duration: DURATION.normal,
          ease: EASE.out,
          onComplete: utils.cleanInlineStyles,
        })
      }
    },
    [diagnostico]
  )

  if (recomendaciones.length === 0 && dominioTemas.length === 0 && gruposRefuerzo.length === 0) {
    return null
  }

  return (
    <Card
      title="Diagnóstico pedagógico del curso"
      icon={Compass}
      description="Recomendaciones accionables, mapa de dominio por tema y grupos sugeridos de refuerzo generados a partir de los resultados."
    >
      <div ref={rootRef} className="flex flex-col gap-5">
      {recomendaciones.length > 0 && (
        <div className="rounded-lg border border-moss-200 bg-moss-50/60 p-4 flex flex-col gap-2.5">
          <h4 className="text-sm font-semibold text-moss-800 flex items-center gap-1.5">
            <Lightbulb size={15} className="text-moss-600 shrink-0" aria-hidden="true" />
            Recomendaciones para tu clase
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

      {dominioTemas.length > 0 && (
        <div className="flex flex-col gap-3">
          <div className="flex items-baseline justify-between gap-2">
            <h4 className="text-sm font-semibold text-ink">Dominio por tema</h4>
            <span className="text-xs text-ink-muted">Ordenado de menor a mayor dominio</span>
          </div>
          <div className="flex flex-col gap-2.5">
            {dominioTemas.map((t, idx) => {
              const barraColor =
                t.estado === 'dominado' ? 'bg-moss-500' : t.estado === 'en_proceso' ? 'bg-ochre' : 'bg-danger'
              const mostrarMateria = t.materia && t.materia.toLowerCase() !== (t.tema || '').toLowerCase()
              return (
                <div key={`${t.materia}-${t.tema}-${idx}`} className="rounded-lg border border-line bg-paper/40 px-4 py-3 flex flex-col gap-2">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-2 min-w-0">
                      <span className="text-sm font-medium text-ink">{t.tema}</span>
                      {mostrarMateria && <span className="text-xs text-ink-muted">· {t.materia}</span>}
                      <Badge tone={tonoEstadoTema(t.estado)}>{etiquetaEstadoTema(t.estado)}</Badge>
                    </div>
                    <div className="flex items-center gap-3 text-xs text-ink-muted tnum shrink-0">
                      <span>{plural(t.intentos, 'intento', 'intentos')}</span>
                      <span className="text-sm font-semibold text-ink">{Math.round(t.promedio)}%</span>
                    </div>
                  </div>
                  <div className="h-2 w-full rounded-full bg-line overflow-hidden" aria-hidden="true">
                    <div
                      data-diag-bar=""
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
        </div>
      )}

      {gruposRefuerzo.length > 0 && (
        <div className="flex flex-col gap-3">
          <div className="flex items-baseline justify-between gap-2">
            <h4 className="text-sm font-semibold text-ink flex items-center gap-1.5">
              <Users size={15} className="text-moss-500 shrink-0" aria-hidden="true" />
              Grupos de refuerzo sugeridos
            </h4>
            <span className="text-xs text-ink-muted">Haz clic en un estudiante para ver su progreso</span>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            {gruposRefuerzo.map((grupo, idx) => (
              <div key={`${grupo.tipo}-${grupo.tema}-${idx}`} data-refuerzo-card="" className="rounded-lg border border-line bg-surface p-4 flex flex-col gap-3">
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <span className="text-sm font-semibold text-ink">{grupo.tema}</span>
                      <Badge tone={grupo.tipo === 'error' ? 'clay' : 'warning'}>
                        {grupo.tipo === 'error' ? 'Error común' : 'Tema débil'}
                      </Badge>
                    </div>
                    <p className="text-xs text-ink-muted mt-0.5 tnum">
                      {plural(grupo.cantidad_estudiantes, 'estudiante', 'estudiantes')} · promedio {Number(grupo.promedio).toFixed(1)}%
                    </p>
                  </div>
                </div>
                <div className="flex flex-wrap gap-1.5">
                  {(grupo.estudiantes || []).map((est) => (
                    <button
                      key={est.student_id}
                      type="button"
                      onClick={() => onSeleccionarEstudiante(est)}
                      className="inline-flex items-center gap-1.5 rounded-md border border-line-strong bg-paper px-2.5 py-1 text-xs font-medium text-ink hover:border-moss-400 hover:bg-moss-50 hover:text-moss-800 transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-moss-300"
                    >
                      <span>{est.nombre}</span>
                      <span className="text-ink-muted tnum">{Math.round(est.promedio)}</span>
                    </button>
                  ))}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
      </div>
    </Card>
  )
}

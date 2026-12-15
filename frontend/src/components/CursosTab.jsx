import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { Calendar, Check, CheckCircle2, KeyRound, Plus, RefreshCw, RotateCcw, Star, X } from 'lucide-react'
import { enviarJson, formatearFecha, pedirJson } from '../api.js'
import { etiquetaRol } from '../formatters.js'
import { DURATION, EASE, popElement, pulseElement, useEntrance } from '../motion.js'
import Spinner from './Spinner.jsx'
import SubNav, { SubNavPanel } from './SubNav.jsx'
import ProgresoPanel from './ProgresoPanel.jsx'
import CargaEstudiantes from './CargaEstudiantes.jsx'
import {
  Badge,
  Button,
  Card,
  CopyButton,
  EmptyState,
  Field,
  FormFooter,
  Input,
  Notice,
  SearchInput,
  Select,
  SubViewHeader,
  Switch,
  Table,
  THead,
  Th,
  TBody,
  Tr,
  Td,
} from './ui'

const CODIGO = 'font-display tracking-widest tnum'
const SUGERENCIAS_CURSO = ['Base de Datos', 'Programación', 'Estructuras de Datos', 'Redes', 'Matemática', 'Algoritmos']
const PARALELOS_PRESET = ['A', 'B', 'C', 'D', 'E', 'Único']

function formatearRangoPeriodo(inicio, fin) {
  const fmt = (iso) => {
    if (!iso) return ''
    const m = String(iso).match(/^(\d{4})-(\d{2})-(\d{2})$/)
    if (!m) return iso
    return new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3])).toLocaleDateString('es-EC', {
      day: 'numeric',
      month: 'short',
      year: 'numeric',
    })
  }
  const a = fmt(inicio)
  const b = fmt(fin)
  if (a && b) return `${a} – ${b}`
  if (a) return `Desde ${a}`
  if (b) return `Hasta ${b}`
  return ''
}

export default function CursosTab({ sesion, onSesionExpirada, onCredencialesPendientes }) {
  // vista: { tipo: 'lista' } | { tipo: 'form', curso? } | { tipo: 'detalle', id }
  const [vista, setVista] = useState({ tipo: 'lista' })
  const [credencialesPendientes, setCredencialesPendientes] = useState(false)

  const actualizarPendientes = useCallback(
    (valor) => {
      const pendiente = Boolean(valor)
      setCredencialesPendientes(pendiente)
      onCredencialesPendientes?.(pendiente)
    },
    [onCredencialesPendientes]
  )

  const volver = () => {
    if (
      credencialesPendientes &&
      !window.confirm(
        'Aún no descargas las credenciales de los estudiantes cargados. Solo se pueden bajar una vez. ¿Salir sin descargar?'
      )
    ) {
      return
    }
    actualizarPendientes(false)
    setVista({ tipo: 'lista' })
  }

  if (vista.tipo === 'form') {
    return <FormCurso curso={vista.curso} sesion={sesion} onSesionExpirada={onSesionExpirada} onListo={volver} onCancelar={volver} />
  }
  if (vista.tipo === 'detalle') {
    return (
      <DetalleCurso
        id={vista.id}
        sesion={sesion}
        onSesionExpirada={onSesionExpirada}
        onVolver={volver}
        onCredencialesPendientes={actualizarPendientes}
      />
    )
  }
  return (
    <ListaCursos
      sesion={sesion}
      onSesionExpirada={onSesionExpirada}
      onNuevo={() => setVista({ tipo: 'form' })}
      onEditar={(curso) => setVista({ tipo: 'form', curso })}
      onAbrir={(id) => setVista({ tipo: 'detalle', id })}
    />
  )
}

function ListaCursos({ sesion, onSesionExpirada, onNuevo, onEditar, onAbrir }) {
  const esAdmin = sesion.role === 'admin'
  const [cursos, setCursos] = useState(null)
  const [periodos, setPeriodos] = useState([])
  const [periodoFiltro, setPeriodoFiltro] = useState('')
  const [cargando, setCargando] = useState(false)
  const [error, setError] = useState('')
  const [archivados, setArchivados] = useState(false)
  const [confirmando, setConfirmando] = useState(null)
  const [ocupadoId, setOcupadoId] = useState(null)
  const rootRef = useRef(null)

  useEntrance(rootRef, { y: 8, duration: DURATION.fast, ease: EASE.out }, [])

  useEffect(() => {
    let cancelado = false
    pedirJson('/periodos?incluir_cerrados=true', sesion, onSesionExpirada, 'No se pudieron cargar los períodos.')
      .then((data) => {
        if (!cancelado) setPeriodos(data?.periodos || [])
      })
      .catch(() => {
        if (!cancelado) setPeriodos([])
      })
    return () => {
      cancelado = true
    }
  }, [sesion, onSesionExpirada])

  const cargar = useCallback(async () => {
    setCargando(true)
    try {
      const params = new URLSearchParams({ incluir_archivados: archivados ? 'true' : 'false' })
      if (periodoFiltro) params.set('periodo_id', periodoFiltro)
      setCursos(await pedirJson(`/docente/cursos?${params.toString()}`, sesion, onSesionExpirada, 'No se pudieron cargar los cursos.'))
      setError('')
    } catch (err) {
      setError(err.message)
    } finally {
      setCargando(false)
    }
  }, [archivados, periodoFiltro, sesion, onSesionExpirada])

  useEffect(() => {
    cargar()
  }, [cargar])

  async function archivar(id) {
    setOcupadoId(id)
    try {
      await enviarJson('DELETE', `/docente/cursos/${id}`, undefined, sesion, onSesionExpirada, 'No se pudo archivar el curso.')
      setConfirmando(null)
      await cargar()
    } catch (err) {
      setError(err.message)
    } finally {
      setOcupadoId(null)
    }
  }

  async function restaurar(id) {
    setOcupadoId(id)
    setError('')
    try {
      await enviarJson('POST', `/docente/cursos/${id}/restaurar`, undefined, sesion, onSesionExpirada, 'No se pudo restaurar el curso.')
      await cargar()
    } catch (err) {
      setError(err.message)
    } finally {
      setOcupadoId(null)
    }
  }

  return (
    <div ref={rootRef} className="flex flex-col gap-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <div className="inline-flex items-center gap-2.5 rounded-lg border border-line bg-surface px-3 py-1.5">
            <Switch checked={archivados} onChange={setArchivados} label="Mostrar cursos archivados" />
            <span className="text-sm text-ink-muted">Mostrar archivados</span>
          </div>
          {cargando && cursos !== null && <Spinner label="Actualizando..." />}
        </div>
        <Button onClick={onNuevo}>
          <Plus size={15} />
          Nuevo curso
        </Button>
      </div>

      {periodos.length > 0 && (
        <div className="flex flex-wrap items-center gap-2" role="group" aria-label="Filtrar cursos por período académico">
          <button
            type="button"
            aria-pressed={periodoFiltro === ''}
            onClick={() => setPeriodoFiltro('')}
            className={`inline-flex items-center gap-1.5 rounded-full border px-3.5 py-1.5 text-xs font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-moss-300 ${
              periodoFiltro === ''
                ? 'bg-moss-500 text-white border-moss-500'
                : 'bg-surface text-ink-muted border-line-strong hover:border-moss-400 hover:text-moss-700'
            }`}
          >
            Todos los períodos
          </button>
          {periodos.map((p) => {
            const activo = periodoFiltro === String(p.id)
            return (
              <button
                key={p.id}
                type="button"
                aria-pressed={activo}
                onClick={() => setPeriodoFiltro(String(p.id))}
                className={`inline-flex items-center gap-1.5 rounded-full border px-3.5 py-1.5 text-xs font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-moss-300 ${
                  activo
                    ? 'bg-moss-500 text-white border-moss-500'
                    : p.activo
                      ? 'bg-surface text-ink border-line-strong hover:border-moss-400 hover:text-moss-700'
                      : 'bg-paper text-ink-faint border-line hover:border-line-strong hover:text-ink-muted'
                }`}
              >
                {p.es_vigente && (
                  <span
                    className={`w-1.5 h-1.5 rounded-full ${activo ? 'bg-ochre-50' : 'bg-moss-500'}`}
                    aria-hidden="true"
                  />
                )}
                <span>{p.nombre}</span>
                {p.es_vigente && (
                  <span className={`text-[10px] uppercase tracking-wide ${activo ? 'text-moss-100' : 'text-moss-600'}`}>
                    Vigente
                  </span>
                )}
                {!p.activo && (
                  <span className={`text-[10px] ${activo ? 'text-moss-100' : 'text-ink-faint'}`}>(Cerrado)</span>
                )}
              </button>
            )
          })}
        </div>
      )}

      {error && <Notice tone="danger">{error}</Notice>}
      {!cursos && !error && <Spinner label="Cargando cursos..." />}
      {cursos && cursos.length === 0 && (
        <EmptyState
          title={
            periodoFiltro
              ? 'No hay cursos en este período'
              : archivados
                ? 'Todavía no tienes cursos'
                : 'No tienes cursos activos'
          }
        >
          {periodoFiltro
            ? 'Prueba seleccionando otro período arriba o crea un curso nuevo para este ciclo.'
            : archivados
              ? 'Crea un curso para obtener un código de inscripción que tus estudiantes puedan usar, o carga a todo el grupo con un Excel.'
              : 'Crea un curso nuevo o marca "Mostrar archivados" arriba si quieres ver y restaurar cursos archivados.'}
        </EmptyState>
      )}
      {cursos && cursos.length > 0 && (
        <Table>
          <THead>
            <Th>Curso</Th>
            <Th>Paralelo</Th>
            <Th>Período</Th>
            {esAdmin && <Th>Docente</Th>}
            <Th align="right">Estudiantes</Th>
            <Th>Código</Th>
            <Th>Estado</Th>
            <Th />
          </THead>
          <TBody>
            {cursos.map((c) => {
              const ocupado = ocupadoId === c.id
              return (
                <Tr key={c.id}>
                  <Td className="font-medium">{c.nombre}</Td>
                  <Td>{c.paralelo || '--'}</Td>
                  <Td>
                    {c.periodo ? (
                      <Badge tone={c.periodo_activo === false ? 'neutral' : 'moss'}>
                        {c.periodo}
                        {c.periodo_activo === false && <span className="text-ink-faint font-normal">· Cerrado</span>}
                      </Badge>
                    ) : (
                      <span className="text-xs text-ink-faint">Sin período</span>
                    )}
                  </Td>
                  {esAdmin && <Td>{c.docente || '--'}</Td>}
                  <Td align="right" numeric>
                    {c.estudiantes}
                  </Td>
                  <Td>
                    <span className="inline-flex items-center gap-2">
                      <span className={`${CODIGO} text-base`}>{c.codigo_inscripcion}</span>
                      <CopyButton texto={c.codigo_inscripcion} label={`Copiar código de ${c.nombre}`} variant="ghost" />
                    </span>
                  </Td>
                  <Td>
                    <Badge tone={c.activo ? 'moss' : 'neutral'}>{c.activo ? 'Activo' : 'Archivado'}</Badge>
                  </Td>
                  <Td align="right">
                    {confirmando === c.id ? (
                      <span className="inline-flex items-center gap-2">
                        <span className="text-xs text-ink-muted">¿Archivar este curso?</span>
                        <Button variant="danger" size="sm" disabled={ocupado} onClick={() => archivar(c.id)}>
                          {ocupado ? 'Archivando...' : 'Sí, archivar'}
                        </Button>
                        <Button variant="secondary" size="sm" disabled={ocupado} onClick={() => setConfirmando(null)}>
                          Cancelar
                        </Button>
                      </span>
                    ) : (
                      <span className="inline-flex items-center gap-2">
                        <Button variant="secondary" size="sm" onClick={() => onAbrir(c.id)} disabled={ocupado}>
                          Abrir
                        </Button>
                        <Button variant="ghost" size="sm" onClick={() => onEditar(c)} disabled={ocupado}>
                          Editar
                        </Button>
                        {c.activo ? (
                          <Button variant="ghost" size="sm" onClick={() => setConfirmando(c.id)} disabled={ocupado}>
                            Archivar
                          </Button>
                        ) : (
                          <Button variant="secondary" size="sm" onClick={() => restaurar(c.id)} disabled={ocupado}>
                            <RotateCcw size={13} />
                            {ocupado ? 'Restaurando...' : 'Restaurar'}
                          </Button>
                        )}
                      </span>
                    )}
                  </Td>
                </Tr>
              )
            })}
          </TBody>
        </Table>
      )}
    </div>
  )
}

function FormCurso({ curso, sesion, onSesionExpirada, onListo, onCancelar }) {
  const esAdmin = sesion.role === 'admin'
  const paraleloInicial = curso?.paralelo || ''
  const esParaleloPersonalizadoInicial = Boolean(paraleloInicial && !PARALELOS_PRESET.includes(paraleloInicial))

  const [nombre, setNombre] = useState(curso?.nombre || '')
  const [paralelo, setParalelo] = useState(paraleloInicial)
  const [otroParaleloActivo, setOtroParaleloActivo] = useState(esParaleloPersonalizadoInicial)

  // Período: modo 'id' (periodo_id), 'legacy' (texto heredado sin id), o 'ninguno'
  const [modoPeriodo, setModoPeriodo] = useState(() => {
    if (curso?.periodo_id) return 'id'
    if (curso?.periodo) return 'legacy'
    return 'ninguno'
  })
  const [periodoId, setPeriodoId] = useState(curso?.periodo_id ? String(curso.periodo_id) : '')
  const [periodosActivos, setPeriodosActivos] = useState(null)
  const periodoTocadoRef = useRef(false)

  const [docenteId, setDocenteId] = useState(curso?.docente_id ? String(curso.docente_id) : '')
  const [docentes, setDocentes] = useState([])
  const [error, setError] = useState('')
  const [enviando, setEnviando] = useState(false)
  const formRootRef = useRef(null)
  const previewRef = useRef(null)
  const previewMountedRef = useRef(false)

  useEntrance(formRootRef, { y: 10, duration: DURATION.normal, ease: EASE.out }, [])

  useEffect(() => {
    if (!previewRef.current) return undefined
    if (!previewMountedRef.current) {
      previewMountedRef.current = true
      return undefined
    }
    const anim = pulseElement(previewRef.current, { scale: 1.012, duration: 240 })
    return () => {
      try {
        anim?.revert?.()
      } catch {
        // ignore
      }
    }
  }, [paralelo, modoPeriodo, periodoId, docenteId])

  useEffect(() => {
    let cancelado = false
    pedirJson('/periodos', sesion, onSesionExpirada, 'No se pudieron cargar los períodos académicos.')
      .then((data) => {
        if (cancelado) return
        const lista = data?.periodos || []
        setPeriodosActivos(lista)
        if (!curso && !periodoTocadoRef.current && data?.vigente_id) {
          setModoPeriodo('id')
          setPeriodoId(String(data.vigente_id))
        }
      })
      .catch(() => {
        if (!cancelado) setPeriodosActivos([])
      })
    return () => {
      cancelado = true
    }
  }, [curso, sesion, onSesionExpirada])

  useEffect(() => {
    if (!esAdmin) return
    pedirJson('/admin/docentes', sesion, onSesionExpirada, 'No se pudieron cargar los docentes.')
      .then((data) => setDocentes(data.filter((d) => d.activo)))
      .catch((err) => setError(err.message))
  }, [esAdmin, sesion, onSesionExpirada])

  function seleccionarParaleloPreset(valor) {
    setOtroParaleloActivo(false)
    setParalelo((actual) => (actual === valor ? '' : valor))
  }

  function activarOtroParalelo() {
    setOtroParaleloActivo(true)
    if (PARALELOS_PRESET.includes(paralelo)) {
      setParalelo('')
    }
  }

  function seleccionarPeriodoId(id) {
    periodoTocadoRef.current = true
    setModoPeriodo('id')
    setPeriodoId(String(id))
  }

  function seleccionarSinPeriodo() {
    periodoTocadoRef.current = true
    setModoPeriodo('ninguno')
    setPeriodoId('')
  }

  function seleccionarPeriodoLegacy() {
    periodoTocadoRef.current = true
    setModoPeriodo('legacy')
    setPeriodoId('')
  }

  async function enviar(event) {
    event.preventDefault()
    if (!nombre.trim()) return setError('Ingresa el nombre del curso.')

    const body = {
      nombre: nombre.trim(),
      paralelo: paralelo.trim() || null,
    }
    if (modoPeriodo === 'id' && periodoId) {
      body.periodo_id = Number(periodoId)
    } else if (modoPeriodo === 'legacy' && curso?.periodo) {
      body.periodo = curso.periodo
    } else {
      body.periodo_id = null
      body.periodo = null
    }
    if (esAdmin && docenteId) body.docente_id = Number(docenteId)

    setEnviando(true)
    setError('')
    try {
      if (curso) await enviarJson('PUT', `/docente/cursos/${curso.id}`, body, sesion, onSesionExpirada, 'No se pudo guardar el curso.')
      else await enviarJson('POST', '/docente/cursos', body, sesion, onSesionExpirada, 'No se pudo crear el curso.')
      onListo()
    } catch (err) {
      setError(err.message)
      setEnviando(false)
    }
  }

  const periodoCerradoActual =
    curso?.periodo_id && periodosActivos !== null && !periodosActivos.some((p) => p.id === curso.periodo_id)
      ? { id: curso.periodo_id, nombre: curso.periodo || 'Período asignado' }
      : null

  const periodoLegacyActual = !curso?.periodo_id && curso?.periodo ? curso.periodo : null

  const periodoSeleccionadoNombre = (() => {
    if (modoPeriodo === 'id' && periodoId) {
      const activo = (periodosActivos || []).find((p) => String(p.id) === periodoId)
      if (activo) return activo.nombre
      if (periodoCerradoActual && String(periodoCerradoActual.id) === periodoId) return periodoCerradoActual.nombre
    }
    if (modoPeriodo === 'legacy' && periodoLegacyActual) return periodoLegacyActual
    return ''
  })()

  const docentePreview = (() => {
    if (esAdmin && docenteId) {
      const encontrado = docentes.find((d) => String(d.id) === docenteId)
      if (encontrado) return `@${encontrado.username}`
    }
    if (curso?.docente) return `@${curso.docente}`
    return `@${sesion.username}`
  })()

  return (
    <div ref={formRootRef} className="flex flex-col gap-6">
      <SubViewHeader
        backLabel="Volver a cursos"
        onBack={onCancelar}
        title={curso ? 'Editar curso' : 'Nuevo curso'}
        subtitle={
          curso
            ? `Actualiza la identidad y organización académica de ${curso.nombre}.`
            : 'Diseña tu curso y visualiza en tiempo real cómo lo verán tus estudiantes al inscribirse.'
        }
      />

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
        <Card className="lg:col-span-7">
          <form onSubmit={enviar} noValidate className="flex flex-col gap-6">
            {/* 01 Identidad del curso */}
            <div className="flex flex-col gap-4">
              <div className="flex items-center gap-2">
                <span className="font-display text-xs font-semibold text-moss-700 bg-moss-50 border border-moss-200 rounded-md px-2 py-0.5 tnum">
                  01
                </span>
                <span className="text-xs font-semibold uppercase tracking-wide text-ink-muted">Identidad del curso</span>
              </div>

              <div className="flex flex-col gap-2">
                <Field label="Nombre del curso">
                  <Input
                    type="text"
                    maxLength={80}
                    value={nombre}
                    onChange={(e) => setNombre(e.target.value)}
                    placeholder="Ej. Base de Datos"
                    autoFocus
                    disabled={enviando}
                  />
                </Field>
                <div className="flex flex-wrap items-center gap-1.5">
                  <span className="text-xs text-ink-faint mr-1">Sugerencias:</span>
                  {SUGERENCIAS_CURSO.map((materia) => {
                    const activo = nombre.trim().toLowerCase() === materia.toLowerCase()
                    return (
                      <button
                        key={materia}
                        type="button"
                        onClick={() => setNombre(materia)}
                        disabled={enviando}
                        className={`rounded-md border px-2.5 py-1 text-xs font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-moss-300 ${
                          activo
                            ? 'bg-moss-500 text-white border-moss-500'
                            : 'bg-paper text-ink-muted border-line-strong hover:border-moss-400 hover:text-moss-700'
                        }`}
                      >
                        {materia}
                      </button>
                    )
                  })}
                </div>
              </div>

              <div className="flex flex-col gap-2">
                <span className="text-sm font-medium text-ink">Paralelo (opcional)</span>
                <div className="flex flex-wrap items-center gap-2" role="group" aria-label="Selector de paralelo">
                  {PARALELOS_PRESET.map((p) => {
                    const activo = !otroParaleloActivo && paralelo === p
                    return (
                      <button
                        key={p}
                        type="button"
                        aria-pressed={activo}
                        onClick={() => seleccionarParaleloPreset(p)}
                        disabled={enviando}
                        className={`min-w-[2.5rem] rounded-lg border px-3 py-1.5 text-xs font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-moss-300 ${
                          activo
                            ? 'bg-moss-500 text-white border-moss-500'
                            : 'bg-surface text-ink border-line-strong hover:border-moss-400 hover:text-moss-700'
                        }`}
                      >
                        {p}
                      </button>
                    )
                  })}
                  <button
                    type="button"
                    aria-pressed={otroParaleloActivo}
                    onClick={activarOtroParalelo}
                    disabled={enviando}
                    className={`rounded-lg border px-3 py-1.5 text-xs font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-moss-300 ${
                      otroParaleloActivo
                        ? 'bg-moss-500 text-white border-moss-500'
                        : 'bg-paper text-ink-muted border-line-strong hover:border-moss-400 hover:text-moss-700'
                    }`}
                  >
                    Otro
                  </button>
                </div>
                {otroParaleloActivo && (
                  <Input
                    type="text"
                    maxLength={20}
                    value={paralelo}
                    onChange={(e) => setParalelo(e.target.value)}
                    placeholder="Ej. Matutino, Nocturno, Grupo 2"
                    aria-label="Paralelo personalizado"
                    disabled={enviando}
                    className="mt-1"
                  />
                )}
              </div>
            </div>

            {/* 02 Organización académica */}
            <div className="flex flex-col gap-4 border-t border-line pt-5">
              <div className="flex items-center gap-2">
                <span className="font-display text-xs font-semibold text-moss-700 bg-moss-50 border border-moss-200 rounded-md px-2 py-0.5 tnum">
                  02
                </span>
                <span className="text-xs font-semibold uppercase tracking-wide text-ink-muted">
                  Organización académica
                </span>
              </div>

              <div className="flex flex-col gap-2.5">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-sm font-medium text-ink">Período académico</span>
                  <span className="text-xs text-ink-faint">Opcional</span>
                </div>

                {periodosActivos === null ? (
                  <Spinner label="Cargando períodos activos..." />
                ) : (
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                    {periodoCerradoActual && (
                      <button
                        type="button"
                        aria-pressed={modoPeriodo === 'id' && periodoId === String(periodoCerradoActual.id)}
                        onClick={() => seleccionarPeriodoId(periodoCerradoActual.id)}
                        disabled={enviando}
                        className={`text-left rounded-lg border px-3.5 py-2.5 transition-colors flex flex-col gap-1 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-moss-300 ${
                          modoPeriodo === 'id' && periodoId === String(periodoCerradoActual.id)
                            ? 'border-ochre bg-ochre-50/70 ring-1 ring-ochre/40'
                            : 'border-line-strong bg-paper/60 hover:border-ink-faint'
                        }`}
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="text-sm font-semibold text-ink">{periodoCerradoActual.nombre}</span>
                          <Badge tone="neutral">Cerrado · actual</Badge>
                        </div>
                        <span className="text-xs text-ink-muted">Conservar período asignado</span>
                      </button>
                    )}

                    {periodoLegacyActual && (
                      <button
                        type="button"
                        aria-pressed={modoPeriodo === 'legacy'}
                        onClick={seleccionarPeriodoLegacy}
                        disabled={enviando}
                        className={`text-left rounded-lg border px-3.5 py-2.5 transition-colors flex flex-col gap-1 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-moss-300 ${
                          modoPeriodo === 'legacy'
                            ? 'border-ochre bg-ochre-50/70 ring-1 ring-ochre/40'
                            : 'border-line-strong bg-paper/60 hover:border-ink-faint'
                        }`}
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="text-sm font-semibold text-ink">{periodoLegacyActual}</span>
                          <Badge tone="neutral">Texto actual</Badge>
                        </div>
                        <span className="text-xs text-ink-muted">O elige un período activo para vincularlo</span>
                      </button>
                    )}

                    {periodosActivos.map((p) => {
                      const seleccionado = modoPeriodo === 'id' && periodoId === String(p.id)
                      const rango = formatearRangoPeriodo(p.fecha_inicio, p.fecha_fin)
                      return (
                        <button
                          key={p.id}
                          type="button"
                          aria-pressed={seleccionado}
                          onClick={() => seleccionarPeriodoId(p.id)}
                          disabled={enviando}
                          className={`text-left rounded-lg border px-3.5 py-2.5 transition-colors flex flex-col gap-1 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-moss-300 ${
                            seleccionado
                              ? 'border-moss-500 bg-moss-50/75 ring-1 ring-moss-300/60'
                              : 'border-line-strong bg-surface hover:border-moss-400'
                          }`}
                        >
                          <div className="flex items-center justify-between gap-2">
                            <span className="text-sm font-semibold text-ink flex items-center gap-1.5">
                              {p.nombre}
                              {p.es_vigente && (
                                <Badge tone="moss">
                                  <Star size={10} />
                                  Vigente
                                </Badge>
                              )}
                            </span>
                            {seleccionado && <CheckCircle2 size={15} className="text-moss-600 shrink-0" />}
                          </div>
                          <span className="text-xs text-ink-muted tnum">
                            {rango || 'Período activo'}
                          </span>
                        </button>
                      )
                    })}

                    <button
                      type="button"
                      aria-pressed={modoPeriodo === 'ninguno'}
                      onClick={seleccionarSinPeriodo}
                      disabled={enviando}
                      className={`text-left rounded-lg border px-3.5 py-2.5 transition-colors flex items-center justify-between gap-2 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-moss-300 ${
                        modoPeriodo === 'ninguno'
                          ? 'border-moss-500 bg-moss-50/60 ring-1 ring-moss-300/60'
                          : 'border-line bg-paper/50 hover:border-line-strong'
                      }`}
                    >
                      <div>
                        <span className="text-sm font-medium text-ink block">Sin período</span>
                        <span className="text-xs text-ink-muted">Dejar sin ciclo asignado</span>
                      </div>
                      {modoPeriodo === 'ninguno' && <CheckCircle2 size={15} className="text-moss-600 shrink-0" />}
                    </button>
                  </div>
                )}
              </div>

              {esAdmin && (
                <Field
                  label="Docente responsable"
                  help={curso ? undefined : 'Si no eliges uno, el curso queda asignado a tu cuenta.'}
                >
                  <Select value={docenteId} onChange={(e) => setDocenteId(e.target.value)} disabled={enviando}>
                    <option value="">{curso ? 'Mantener el docente actual' : 'Yo mismo'}</option>
                    {docentes.map((d) => (
                      <option key={d.id} value={d.id}>
                        {d.nombre ? `${d.nombre} (@${d.username})` : `@${d.username}`} · {etiquetaRol(d.role)}
                      </option>
                    ))}
                  </Select>
                </Field>
              )}
            </div>

            {error && <Notice tone="danger">{error}</Notice>}

            <FormFooter>
              <Button variant="secondary" onClick={onCancelar} disabled={enviando}>
                Cancelar
              </Button>
              <Button type="submit" disabled={enviando}>
                {enviando ? 'Guardando...' : curso ? 'Guardar cambios' : 'Crear curso'}
              </Button>
            </FormFooter>
          </form>
        </Card>

        {/* Live Student-View Course Preview Card */}
        <aside className="lg:col-span-5 lg:sticky lg:top-6">
          <div ref={previewRef} className="bg-surface border border-line rounded-lg overflow-hidden">
            <div className="h-1 bg-ochre" />
            <div className="bg-moss-900 text-paper px-6 py-5 flex flex-col gap-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="text-[11px] font-medium uppercase tracking-widest text-paper/70">
                  Vista del estudiante
                </span>
                <div className="flex flex-wrap items-center gap-1.5">
                  {periodoSeleccionadoNombre && (
                    <span className="inline-flex items-center gap-1 rounded-md border border-ochre/40 bg-ochre/20 px-2 py-0.5 text-xs font-medium text-ochre-50">
                      <Calendar size={11} />
                      {periodoSeleccionadoNombre}
                    </span>
                  )}
                  {paralelo.trim() && (
                    <span className="inline-flex items-center rounded-md border border-white/15 bg-white/10 px-2 py-0.5 text-xs font-medium text-paper">
                      Paralelo {paralelo.trim()}
                    </span>
                  )}
                </div>
              </div>

              <div>
                <h3 className="font-display text-2xl sm:text-3xl font-medium text-paper leading-tight break-words">
                  {nombre.trim() || 'Nombre de tu curso'}
                </h3>
                <p className="text-xs text-paper/75 mt-2">Docente: {docentePreview}</p>
              </div>

              <div className="inline-flex items-center gap-2 self-start rounded-lg border border-white/15 bg-white/10 px-3 py-1.5 text-xs text-paper">
                <span className="text-paper/70">Código:</span>
                <span className={`${CODIGO} text-sm font-medium text-ochre-50`}>
                  {curso?.codigo_inscripcion || '••••••'}
                </span>
              </div>
            </div>

            <div className="px-6 py-5 flex flex-col gap-3">
              <p className="text-xs font-semibold uppercase tracking-wide text-ink-muted">
                {curso ? 'Herramientas del curso' : 'Al crear el curso podrás'}
              </p>
              <ul className="flex flex-col gap-2.5 text-xs text-ink">
                <li className="flex items-start gap-2">
                  <Check size={14} className="text-moss-600 shrink-0 mt-0.5" />
                  <span>Importar la nómina completa desde Excel con credenciales automáticas.</span>
                </li>
                <li className="flex items-start gap-2">
                  <Check size={14} className="text-moss-600 shrink-0 mt-0.5" />
                  <span>Lanzar partidas en vivo exclusivas para tus estudiantes matriculados.</span>
                </li>
                <li className="flex items-start gap-2">
                  <Check size={14} className="text-moss-600 shrink-0 mt-0.5" />
                  <span>Consultar diagnósticos pedagógicos y alertas por tema en tiempo real.</span>
                </li>
              </ul>
            </div>
          </div>
        </aside>
      </div>
    </div>
  )
}

function DetalleCurso({ id, sesion, onSesionExpirada, onVolver, onCredencialesPendientes }) {
  const [curso, setCurso] = useState(null)
  const [estudiantes, setEstudiantes] = useState(null)
  const [seccionActiva, setSeccionActiva] = useState('estudiantes')
  const [credencialesPendientes, setCredencialesPendientes] = useState(false)
  const [busqueda, setBusqueda] = useState('')
  const [error, setError] = useState('')
  const [accionError, setAccionError] = useState('')
  const [confirmaCodigo, setConfirmaCodigo] = useState(false)
  const [regenerando, setRegenerando] = useState(false)
  const [quitando, setQuitando] = useState(null) // student_id en confirmación
  const [quitandoCargando, setQuitandoCargando] = useState(false)
  const [confirmaReset, setConfirmaReset] = useState(null) // student_id en confirmación
  const [reseteando, setReseteando] = useState(false)
  const [claveTemporal, setClaveTemporal] = useState(null) // { nombre, usuario, password_temporal }
  const [seleccionado, setSeleccionado] = useState(null)
  const progresoRef = useRef(null)
  const pendingScrollRef = useRef(false)
  const detailRef = useRef(null)
  const codigoRef = useRef(null)
  const importarRef = useRef(null)

  const manejarCredencialesPendientes = useCallback(
    (valor) => {
      const pendiente = Boolean(valor)
      setCredencialesPendientes(pendiente)
      onCredencialesPendientes?.(pendiente)
    },
    [onCredencialesPendientes]
  )

  useEffect(() => {
    setSeccionActiva('estudiantes')
  }, [id])

  useEntrance(detailRef, { y: 10, duration: DURATION.normal, ease: EASE.out, enabled: Boolean(curso && estudiantes) }, [
    Boolean(curso && estudiantes),
    id,
  ])

  useLayoutEffect(() => {
    if (!curso?.codigo_inscripcion || !codigoRef.current) return undefined
    const anim = popElement(codigoRef.current, { fromScale: 0.9, withOpacity: true })
    return () => {
      try {
        anim?.revert()
      } catch {
        // ignore
      }
    }
  }, [curso?.codigo_inscripcion])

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
    importarRef,
    {
      y: 8,
      duration: DURATION.fast,
      ease: EASE.out,
      enabled: Boolean(curso && estudiantes) && seccionActiva === 'importar',
    },
    [Boolean(curso && estudiantes), seccionActiva]
  )

  const secciones = useMemo(
    () => [
      {
        id: 'estudiantes',
        label: 'Estudiantes',
        badge: estudiantes ? estudiantes.length : undefined,
        badgeTone: 'neutral',
      },
      {
        id: 'importar',
        label: 'Importar estudiantes',
        badge: credencialesPendientes ? 'Pendiente' : undefined,
        badgeTone: 'warning',
      },
    ],
    [estudiantes, credencialesPendientes]
  )

  const cargar = useCallback(async () => {
    try {
      const [c, e] = await Promise.all([
        pedirJson(`/docente/cursos/${id}`, sesion, onSesionExpirada, 'No se pudo cargar el curso.'),
        pedirJson(`/docente/cursos/${id}/estudiantes`, sesion, onSesionExpirada, 'No se pudieron cargar los estudiantes.'),
      ])
      setCurso(c)
      setEstudiantes(e)
      setError('')
    } catch (err) {
      setError(err.message)
    }
  }, [id, sesion, onSesionExpirada])

  useEffect(() => {
    cargar()
  }, [cargar])

  function seleccionarEstudiante(est) {
    const mismoEnEstudiantes = seccionActiva === 'estudiantes' && seleccionado?.student_id === est.student_id
    setSeleccionado(est)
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

  async function regenerar() {
    setRegenerando(true)
    setAccionError('')
    try {
      const data = await enviarJson('POST', `/docente/cursos/${id}/regenerar-codigo`, undefined, sesion, onSesionExpirada, 'No se pudo regenerar el código.')
      setCurso((actual) => ({ ...actual, ...data }))
      setConfirmaCodigo(false)
    } catch (err) {
      setAccionError(err.message)
    } finally {
      setRegenerando(false)
    }
  }

  async function quitar(studentId) {
    setQuitandoCargando(true)
    setAccionError('')
    try {
      await enviarJson('DELETE', `/docente/cursos/${id}/estudiantes/${encodeURIComponent(studentId)}`, undefined, sesion, onSesionExpirada, 'No se pudo quitar al estudiante.')
      setQuitando(null)
      if (seleccionado?.student_id === studentId) setSeleccionado(null)
      await cargar()
    } catch (err) {
      setAccionError(err.message)
    } finally {
      setQuitandoCargando(false)
    }
  }

  async function restablecerClave(est) {
    setReseteando(true)
    setAccionError('')
    try {
      const data = await enviarJson(
        'POST',
        `/docente/estudiantes/${encodeURIComponent(est.student_id)}/reset-password`,
        undefined,
        sesion,
        onSesionExpirada,
        'No se pudo restablecer la contraseña.'
      )
      setConfirmaReset(null)
      setClaveTemporal({
        nombre: est.nombre,
        usuario: data?.usuario || est.usuario,
        password_temporal: data?.password_temporal || '',
      })
    } catch (err) {
      setAccionError(err.message)
    } finally {
      setReseteando(false)
    }
  }

  if (error) {
    return (
      <div className="flex flex-col gap-4">
        <SubViewHeader backLabel="Volver a cursos" onBack={onVolver} />
        <Notice tone="danger">{error}</Notice>
      </div>
    )
  }
  if (!curso || !estudiantes) {
    return (
      <div className="flex flex-col gap-4">
        <SubViewHeader backLabel="Volver a cursos" onBack={onVolver} />
        <Spinner label="Cargando curso..." />
      </div>
    )
  }

  const filtro = busqueda.trim().toLowerCase()
  const filtrados = estudiantes.filter(
    (e) =>
      !filtro ||
      (e.nombre || '').toLowerCase().includes(filtro) ||
      (e.usuario || '').toLowerCase().includes(filtro) ||
      (e.cedula || '').toLowerCase().includes(filtro)
  )

  const subtituloCurso =
    [curso.paralelo && `Paralelo ${curso.paralelo}`, curso.periodo, curso.docente && `Docente: ${curso.docente}`]
      .filter(Boolean)
      .join(' · ') || 'Sin paralelo ni período'

  return (
    <div ref={detailRef} className="flex flex-col gap-6">
      <SubViewHeader
        backLabel="Volver a cursos"
        onBack={onVolver}
        title={curso.nombre}
        badges={<Badge tone={curso.activo ? 'moss' : 'neutral'}>{curso.activo ? 'Activo' : 'Archivado'}</Badge>}
        subtitle={subtituloCurso}
      />

      <Card bodyClassName="px-6 py-5 gap-2">
        <p className="text-xs font-medium text-ink-muted uppercase tracking-wide">Código de inscripción</p>
        <div className="flex flex-wrap items-center gap-3">
          <span ref={codigoRef} className={`${CODIGO} text-4xl md:text-5xl font-medium text-ink inline-block`}>
            {curso.codigo_inscripcion}
          </span>
          <CopyButton texto={curso.codigo_inscripcion} label="Copiar código de inscripción" />
          {confirmaCodigo ? (
            <span className="inline-flex flex-wrap items-center gap-2">
              <span className="text-xs text-ink-muted">El código anterior dejará de funcionar. ¿Continuar?</span>
              <Button variant="danger" size="sm" onClick={regenerar} disabled={regenerando}>
                {regenerando ? 'Regenerando...' : 'Sí, regenerar'}
              </Button>
              <Button variant="secondary" size="sm" onClick={() => setConfirmaCodigo(false)} disabled={regenerando}>
                Cancelar
              </Button>
            </span>
          ) : (
            <Button variant="ghost" size="sm" onClick={() => setConfirmaCodigo(true)} disabled={!curso.activo}>
              <RefreshCw size={13} />
              Regenerar código
            </Button>
          )}
        </div>
        <p className="text-xs text-ink-muted">Tus estudiantes lo ingresan en Mis cursos o al crear su cuenta.</p>
      </Card>

      {accionError && <Notice tone="danger">{accionError}</Notice>}

      {claveTemporal && (
        <div className="border border-ochre/40 bg-ochre-50 rounded-lg p-5 flex flex-col gap-3" role="status">
          <div className="flex items-start justify-between gap-3">
            <div>
              <p className="text-sm font-semibold text-ink">
                Contraseña temporal generada para {claveTemporal.nombre} (@{claveTemporal.usuario})
              </p>
              <p className="text-xs text-ink-muted mt-1">
                Solo se muestra una vez. Entrégala al estudiante; deberá cambiarla al iniciar sesión.
              </p>
            </div>
            <Button variant="ghost" size="sm" onClick={() => setClaveTemporal(null)} aria-label="Cerrar aviso">
              <X size={14} />
            </Button>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <code className="font-mono text-sm font-semibold bg-surface border border-line rounded-md px-3 py-1.5 select-all">
              {claveTemporal.password_temporal}
            </code>
            <CopyButton texto={claveTemporal.password_temporal} label="Copiar contraseña temporal" />
          </div>
        </div>
      )}

      <SubNav secciones={secciones} activa={seccionActiva} onChange={setSeccionActiva} />

      {seccionActiva === 'estudiantes' && (
        <SubNavPanel key="estudiantes">
          {seleccionado && (
            <div ref={progresoRef} className="scroll-mt-6">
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
            </div>
          )}

          <Card title={`Estudiantes (${estudiantes.length})`}>
            {estudiantes.length === 0 ? (
              <EmptyState
                title="Este curso aún no tiene estudiantes"
                action={
                  curso.activo ? (
                    <Button variant="secondary" size="sm" onClick={() => setSeccionActiva('importar')}>
                      Ir a importar estudiantes
                    </Button>
                  ) : null
                }
              >
                Comparte el código de inscripción o importa la nómina desde un archivo Excel o CSV.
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
                      <Th>Cédula</Th>
                      <Th>Correo</Th>
                      <Th align="right">Intentos</Th>
                      <Th align="right">Promedio</Th>
                      <Th>Matrícula</Th>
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
                            <span className="block text-xs text-ink-muted">@{e.usuario}</span>
                          </Td>
                          <Td numeric>{e.cedula || '--'}</Td>
                          <Td>{e.correo || '--'}</Td>
                          <Td align="right" numeric>
                            {e.intentos}
                          </Td>
                          <Td align="right" numeric>
                            {e.intentos > 0 ? Number(e.promedio).toFixed(1) : '--'}
                          </Td>
                          <Td numeric>{formatearFecha(e.fecha_matricula)}</Td>
                          <Td align="right">
                            {quitando === e.student_id ? (
                              <span className="inline-flex flex-wrap items-center justify-end gap-2">
                                <span className="text-xs text-ink-muted">¿Quitar del curso?</span>
                                <Button variant="danger" size="sm" disabled={quitandoCargando} onClick={() => quitar(e.student_id)}>
                                  {quitandoCargando ? 'Quitando...' : 'Sí, quitar'}
                                </Button>
                                <Button variant="secondary" size="sm" disabled={quitandoCargando} onClick={() => setQuitando(null)}>
                                  Cancelar
                                </Button>
                              </span>
                            ) : confirmaReset === e.student_id ? (
                              <span className="inline-flex flex-wrap items-center justify-end gap-2">
                                <span className="text-xs text-ink-muted">¿Generar nueva clave temporal?</span>
                                <Button variant="primary" size="sm" disabled={reseteando} onClick={() => restablecerClave(e)}>
                                  {reseteando ? 'Generando...' : 'Sí, restablecer'}
                                </Button>
                                <Button variant="secondary" size="sm" disabled={reseteando} onClick={() => setConfirmaReset(null)}>
                                  Cancelar
                                </Button>
                              </span>
                            ) : (
                              <span className="inline-flex flex-wrap items-center justify-end gap-1.5">
                                <Button
                                  variant="ghost"
                                  size="sm"
                                  onClick={() => {
                                    setQuitando(null)
                                    setConfirmaReset(e.student_id)
                                  }}
                                  aria-label={`Restablecer clave de ${e.nombre}`}
                                >
                                  <KeyRound size={13} />
                                  Restablecer clave
                                </Button>
                                <Button
                                  variant="ghost"
                                  size="sm"
                                  onClick={() => {
                                    setConfirmaReset(null)
                                    setQuitando(e.student_id)
                                  }}
                                  aria-label={`Quitar a ${e.nombre} del curso`}
                                >
                                  Quitar
                                </Button>
                              </span>
                            )}
                          </Td>
                        </Tr>
                      ))}
                    </TBody>
                  </Table>
                )}
              </>
            )}
          </Card>
        </SubNavPanel>
      )}

      <div
        ref={importarRef}
        role="tabpanel"
        hidden={seccionActiva !== 'importar'}
        className={seccionActiva === 'importar' ? 'flex flex-col gap-6' : 'hidden'}
      >
        {curso.activo ? (
          <CargaEstudiantes
            curso={curso}
            sesion={sesion}
            onSesionExpirada={onSesionExpirada}
            onProcesado={cargar}
            onCredencialesPendientes={manejarCredencialesPendientes}
          />
        ) : (
          <Notice tone="warning">Este curso está archivado: no se pueden cargar estudiantes.</Notice>
        )}
      </div>
    </div>
  )
}

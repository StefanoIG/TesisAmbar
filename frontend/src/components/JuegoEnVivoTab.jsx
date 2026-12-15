import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { CheckCircle2, Clock, FileQuestion, Play, ShieldCheck, SkipForward, Square, Trophy, Users, WifiOff } from 'lucide-react'
import { API_BASE, WS_BASE, fetchConSesion, mensajeDeError } from '../api.js'
import { LETRAS_OPCION, OPCIONES_JUEGO, useCuentaRegresiva } from '../hooks.js'
import { plural } from '../formatters.js'
import Spinner from './Spinner.jsx'
import CursoSelect, { etiquetaCurso, useCursoFiltro } from './CursoSelect.jsx'
import {
  Badge,
  Button,
  Card,
  CopyButton,
  EmptyState,
  Notice,
  SearchInput,
  Table,
  THead,
  Th,
  TBody,
  Tr,
  Td,
  ToggleRow,
} from './ui'

const BACKOFF_MS = [1000, 2000, 4000, 8000, 10000]
const MAX_REINTENTOS = 8
const PIN_STORAGE = 'juegoHostActual'
const TIEMPOS_PRESET = [
  { segundos: '15', etiqueta: '15s', nota: 'Rápido' },
  { segundos: '20', etiqueta: '20s', nota: 'Estándar' },
  { segundos: '30', etiqueta: '30s', nota: 'Pausado' },
  { segundos: '45', etiqueta: '45s', nota: '' },
  { segundos: '60', etiqueta: '60s', nota: '' },
]

function cargarJuegoGuardado() {
  try {
    const raw = sessionStorage.getItem(PIN_STORAGE)
    return raw ? JSON.parse(raw) : null
  } catch {
    return null
  }
}

function guardarJuego(juego) {
  try {
    if (juego) sessionStorage.setItem(PIN_STORAGE, JSON.stringify(juego))
    else sessionStorage.removeItem(PIN_STORAGE)
  } catch {
    // sessionStorage no disponible: la partida igual funciona, solo no sobrevive a un reload.
  }
}

export default function JuegoEnVivoTab({ sesion, onSesionExpirada, onVerHistorial, onJuegoActivoChange }) {
  const [juego, setJuego] = useState(cargarJuegoGuardado) // { pin, link }
  const [cuestionarios, setCuestionarios] = useState(null)
  const [cuestionarioId, setCuestionarioId] = useState('')
  const [busquedaQuiz, setBusquedaQuiz] = useState('')
  const [tiempo, setTiempo] = useState('20')
  const [invitados, setInvitados] = useState(false)
  const [creando, setCreando] = useState(false)
  const [msg, setMsg] = useState(null)
  const [intentoCarga, setIntentoCarga] = useState(0)
  const { cursos, cursoId, setCursoId } = useCursoFiltro(sesion, onSesionExpirada)

  // Al elegir un curso específico, desmarcar "Permitir invitados" por defecto.
  function cambiarCurso(nuevoCursoId) {
    setCursoId(nuevoCursoId)
    if (nuevoCursoId) setInvitados(false)
  }

  useEffect(() => {
    if (!juego) onJuegoActivoChange?.(false)
  }, [juego, onJuegoActivoChange])

  useEffect(() => () => onJuegoActivoChange?.(false), [onJuegoActivoChange])

  useEffect(() => {
    if (juego) return undefined
    let cancelado = false
    async function cargar() {
      try {
        const response = await fetchConSesion(`${API_BASE}/docente/cuestionarios`, {}, sesion.token, onSesionExpirada)
        if (!response.ok) throw new Error(await mensajeDeError(response, 'No se pudieron cargar los cuestionarios.'))
        const data = await response.json()
        if (cancelado) return
        setCuestionarios(data)
        setCuestionarioId((actual) => {
          if (actual && data.some((c) => String(c.id) === String(actual))) return actual
          return data[0] ? String(data[0].id) : ''
        })
      } catch (error) {
        if (!cancelado) {
          setCuestionarios([])
          setMsg({ texto: error.message, ok: false })
        }
      }
    }
    cargar()
    return () => {
      cancelado = true
    }
  }, [juego, intentoCarga, sesion.token, onSesionExpirada])

  function reintentarCarga() {
    setCuestionarios(null)
    setMsg(null)
    setIntentoCarga((n) => n + 1)
  }

  const cuestionariosFiltrados = useMemo(() => {
    if (!cuestionarios) return []
    const q = busquedaQuiz.trim().toLowerCase()
    if (!q) return cuestionarios
    return cuestionarios.filter(
      (c) =>
        (c.titulo || '').toLowerCase().includes(q) ||
        (c.materia || '').toLowerCase().includes(q) ||
        (c.descripcion || '').toLowerCase().includes(q)
    )
  }, [cuestionarios, busquedaQuiz])

  const cuestionarioSeleccionado = useMemo(
    () => (cuestionarios || []).find((c) => String(c.id) === String(cuestionarioId)) || null,
    [cuestionarios, cuestionarioId]
  )

  const cursoSeleccionado = useMemo(
    () => (cursos || []).find((c) => String(c.id) === String(cursoId)) || null,
    [cursos, cursoId]
  )

  async function crearJuego(event) {
    event.preventDefault()
    const segundos = parseInt(tiempo, 10)
    if (!cuestionarioSeleccionado) {
      setMsg({ texto: 'Selecciona un cuestionario.', ok: false })
      return
    }
    if (!segundos || segundos < 5 || segundos > 120) {
      setMsg({ texto: 'El tiempo por pregunta tiene que estar entre 5 y 120 segundos.', ok: false })
      return
    }
    setCreando(true)
    setMsg(null)
    try {
      const response = await fetchConSesion(
        `${API_BASE}/juegos`,
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            cuestionario_id: Number(cuestionarioSeleccionado.id),
            tiempo_por_pregunta: segundos,
            permitir_invitados: invitados,
            curso_id: cursoSeleccionado ? Number(cursoSeleccionado.id) : null,
          }),
        },
        sesion.token,
        onSesionExpirada
      )
      if (!response.ok) throw new Error(await mensajeDeError(response, `No se pudo crear la partida (${response.status}).`))
      const data = await response.json()
      guardarJuego(data)
      setJuego(data)
    } catch (error) {
      setMsg({ texto: error.message, ok: false })
    } finally {
      setCreando(false)
    }
  }

  function nuevaPartida() {
    guardarJuego(null)
    setJuego(null)
    setMsg(null)
    onJuegoActivoChange?.(false)
  }

  if (!juego) {
    const segundosNum = parseInt(tiempo, 10) || 20
    const totalPreguntas = cuestionarioSeleccionado?.total_preguntas || 0
    const duracionEstimadaMin = Math.max(1, Math.ceil((totalPreguntas * (segundosNum + 5)) / 60))
    const accesoInfo = cursoSeleccionado
      ? invitados
        ? { label: 'Matriculados + invitados', tone: 'warning' }
        : { label: 'Solo matriculados', tone: 'moss' }
      : invitados
        ? { label: 'Invitados permitidos', tone: 'warning' }
        : { label: 'Cuentas registradas', tone: 'neutral' }

    if (cuestionarios === null) {
      return <Spinner label="Cargando cuestionarios..." />
    }
    if (cuestionarios.length === 0) {
      return (
        <Card
          className="max-w-2xl"
          title="Consola de lanzamiento"
          description="Elige un cuestionario, comparte el PIN o el enlace con tus estudiantes y dirige las preguntas en tiempo real."
        >
          {msg && !msg.ok ? (
            <Notice tone="danger">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <span>{msg.texto}</span>
                <Button size="sm" variant="secondary" onClick={reintentarCarga}>
                  Reintentar
                </Button>
              </div>
            </Notice>
          ) : (
            <EmptyState title="No hay cuestionarios disponibles">
              Crea uno en la sección Cuestionarios para poder iniciar una partida en vivo.
            </EmptyState>
          )}
        </Card>
      )
    }

    return (
      <form onSubmit={crearJuego} className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
        {/* Left: Quiz Picker + Rules */}
        <div className="lg:col-span-7 flex flex-col gap-5">
          <Card
            title="01 · Elige el cuestionario"
            description="Selecciona el banco de preguntas que guiará esta partida en vivo."
          >
            {cuestionarios.length > 4 && (
              <SearchInput
                value={busquedaQuiz}
                onChange={setBusquedaQuiz}
                ariaLabel="Buscar cuestionario"
                placeholder="Buscar por título o materia..."
              />
            )}

            {cuestionariosFiltrados.length === 0 ? (
              <EmptyState>No hay cuestionarios que coincidan con «{busquedaQuiz.trim()}».</EmptyState>
            ) : (
              <div
                className="grid grid-cols-1 sm:grid-cols-2 gap-3 max-h-[340px] overflow-y-auto pr-1"
                role="radiogroup"
                aria-label="Seleccionar cuestionario"
              >
                {cuestionariosFiltrados.map((q) => {
                  const seleccionado = String(q.id) === String(cuestionarioId)
                  return (
                    <button
                      key={q.id}
                      type="button"
                      role="radio"
                      aria-checked={seleccionado}
                      onClick={() => setCuestionarioId(String(q.id))}
                      disabled={creando}
                      className={`text-left rounded-lg border p-4 transition-colors flex flex-col justify-between gap-3 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-moss-300 ${
                        seleccionado
                          ? 'border-moss-500 bg-moss-50/75 ring-1 ring-moss-300/60'
                          : 'border-line-strong bg-surface hover:border-moss-400 hover:bg-paper/40'
                      }`}
                    >
                      <div className="flex items-start justify-between gap-2">
                        <p className="text-sm font-semibold text-ink leading-snug line-clamp-2">{q.titulo}</p>
                        {seleccionado ? (
                          <CheckCircle2 size={16} className="text-moss-600 shrink-0 mt-0.5" />
                        ) : (
                          <span className="w-4 h-4 rounded-full border border-line-strong shrink-0 mt-0.5" />
                        )}
                      </div>

                      <div className="flex flex-wrap items-center gap-1.5">
                        {q.materia && <Badge tone="moss">{q.materia}</Badge>}
                        {q.es_ejemplo && <Badge tone="clay">Ejemplo</Badge>}
                        <span className="text-xs text-ink-muted tnum ml-auto">
                          {plural(q.total_preguntas, 'pregunta', 'preguntas')}
                        </span>
                      </div>
                    </button>
                  )
                })}
              </div>
            )}
          </Card>

          <Card
            title="02 · Ritmo y participantes"
            description="Ajusta el ritmo por pregunta y define qué estudiantes pueden entrar a la sala."
          >
            <CursoSelect
              cursos={cursos}
              value={cursoId}
              onChange={cambiarCurso}
              label="Curso destino (opcional)"
              todos="Sala abierta (sin curso específico)"
              help="Si eliges un curso, solo podrán entrar los estudiantes matriculados en él."
            />

            <div className="flex flex-col gap-2">
              <span className="text-sm font-medium text-ink">Tiempo por pregunta</span>
              <div className="flex flex-wrap items-center gap-2" role="group" aria-label="Tiempo por pregunta">
                {TIEMPOS_PRESET.map((preset) => {
                  const activo = tiempo === preset.segundos
                  return (
                    <button
                      key={preset.segundos}
                      type="button"
                      aria-pressed={activo}
                      onClick={() => setTiempo(preset.segundos)}
                      disabled={creando}
                      className={`inline-flex items-center gap-1.5 rounded-lg border px-3.5 py-2 text-xs font-medium tnum transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-moss-300 ${
                        activo
                          ? 'bg-moss-500 text-white border-moss-500'
                          : 'bg-surface text-ink border-line-strong hover:border-moss-400 hover:text-moss-700'
                      }`}
                    >
                      <Clock size={13} className={activo ? 'text-moss-100' : 'text-ink-faint'} />
                      <span className="font-semibold">{preset.etiqueta}</span>
                      {preset.nota && (
                        <span className={activo ? 'text-moss-100' : 'text-ink-muted'}>· {preset.nota}</span>
                      )}
                    </button>
                  )
                })}
              </div>
            </div>

            <ToggleRow
              label="Permitir invitados sin cuenta"
              help={
                cursoSeleccionado
                  ? 'Si lo activas, también podrán entrar invitados sin cuenta aunque el curso esté restringido. Sus resultados no se guardan.'
                  : 'Los invitados participan en la partida pero su resultado no se guarda en ningún progreso.'
              }
              checked={invitados}
              onChange={setInvitados}
              disabled={creando}
            />
          </Card>
        </div>

        {/* Right Sticky: Live Launch Summary Ticket */}
        <aside className="lg:col-span-5 lg:sticky lg:top-6">
          <div className="bg-surface border border-line rounded-lg overflow-hidden">
            <div className="h-1 bg-ochre" />
            <div className="bg-moss-900 text-paper px-6 py-5 flex flex-col gap-3">
              <div className="flex items-center justify-between gap-2">
                <span className="text-[11px] font-medium uppercase tracking-widest text-paper/70">
                  Consola de lanzamiento
                </span>
                <span className="inline-flex items-center gap-1 rounded-md border border-ochre/40 bg-ochre/20 px-2 py-0.5 text-xs font-medium text-ochre-50">
                  En vivo
                </span>
              </div>

              <h3 className="font-display text-2xl font-medium text-paper leading-snug break-words">
                {cuestionarioSeleccionado?.titulo || 'Selecciona un cuestionario'}
              </h3>

              <div className="flex flex-wrap items-center gap-2 text-xs text-paper/80">
                {cuestionarioSeleccionado?.materia && (
                  <span className="rounded-md bg-white/10 border border-white/15 px-2 py-0.5">
                    {cuestionarioSeleccionado.materia}
                  </span>
                )}
                {cuestionarioSeleccionado?.es_ejemplo && (
                  <span className="rounded-md bg-ochre/20 border border-ochre/40 text-ochre-50 px-2 py-0.5">
                    Ejemplo
                  </span>
                )}
              </div>
            </div>

            <div className="px-6 py-5 flex flex-col gap-4">
              <div className="grid grid-cols-3 gap-2.5 text-center">
                <div className="rounded-lg border border-line bg-paper/60 px-2.5 py-2.5">
                  <p className="text-[11px] text-ink-muted">Preguntas</p>
                  <p className="font-display text-xl font-medium text-ink tnum mt-0.5">{totalPreguntas}</p>
                </div>
                <div className="rounded-lg border border-line bg-paper/60 px-2.5 py-2.5">
                  <p className="text-[11px] text-ink-muted">Por pregunta</p>
                  <p className="font-display text-xl font-medium text-ink tnum mt-0.5">{segundosNum}s</p>
                </div>
                <div className="rounded-lg border border-line bg-paper/60 px-2.5 py-2.5">
                  <p className="text-[11px] text-ink-muted">Duración</p>
                  <p className="font-display text-xl font-medium text-ink tnum mt-0.5">~{duracionEstimadaMin}m</p>
                </div>
              </div>

              <div className="border-t border-dashed border-line-strong pt-4 flex flex-col gap-3 text-xs">
                <div className="flex items-start justify-between gap-3">
                  <span className="text-ink-muted inline-flex items-center gap-1.5 shrink-0">
                    <FileQuestion size={13} className="text-ink-faint" />
                    Curso destino
                  </span>
                  <span className="font-medium text-ink text-right">
                    {cursoSeleccionado ? etiquetaCurso(cursoSeleccionado) : 'Sala abierta'}
                  </span>
                </div>
                <div className="flex items-center justify-between gap-3">
                  <span className="text-ink-muted inline-flex items-center gap-1.5 shrink-0">
                    <ShieldCheck size={13} className="text-ink-faint" />
                    Acceso a la sala
                  </span>
                  <Badge tone={accesoInfo.tone}>{accesoInfo.label}</Badge>
                </div>
              </div>

              {msg && <Notice tone={msg.ok ? 'success' : 'danger'}>{msg.texto}</Notice>}

              <Button type="submit" size="lg" full disabled={creando || !cuestionarioSeleccionado}>
                <Play size={15} />
                {creando ? 'Creando sala...' : 'Lanzar sala en vivo'}
              </Button>
            </div>
          </div>
        </aside>
      </form>
    )
  }

  return (
    <ConsolaHost
      juego={juego}
      sesion={sesion}
      onSesionExpirada={onSesionExpirada}
      onNueva={nuevaPartida}
      onVerHistorial={onVerHistorial}
      onJuegoActivoChange={onJuegoActivoChange}
    />
  )
}

function ConsolaHost({ juego, sesion, onSesionExpirada, onNueva, onVerHistorial, onJuegoActivoChange }) {
  const { pin, link } = juego
  const enlace = `${window.location.origin}${link}`

  const [estado, setEstado] = useState('esperando')
  const [jugadores, setJugadores] = useState([])
  const [pregunta, setPregunta] = useState(null)
  const [deadline, setDeadline] = useState(null)
  const [cierre, setCierre] = useState(null)
  const [respondieron, setRespondieron] = useState([])
  const [ranking, setRanking] = useState([])
  const [conectado, setConectado] = useState(false)
  const [errorMsg, setErrorMsg] = useState('')
  const [guardados, setGuardados] = useState(null)
  const [confirmarTerminar, setConfirmarTerminar] = useState(false)

  const wsRef = useRef(null)
  const timerRef = useRef(null)
  const intentosRef = useRef(0)
  const cerradoRef = useRef(false)
  const ultimoErrorRef = useRef('')

  const terminado = estado === 'terminado'

  useEffect(() => {
    const activo = !terminado && !errorMsg
    onJuegoActivoChange?.(activo)
  }, [terminado, errorMsg, onJuegoActivoChange])

  const aplicarPregunta = useCallback((p) => {
    setPregunta(p)
    setCierre(null)
    setRespondieron([])
    setConfirmarTerminar(false)
    setDeadline(Date.now() + (p.tiempo_restante ?? p.tiempo_limite) * 1000)
  }, [])

  const manejarMensaje = useCallback(
    (msg) => {
      switch (msg.tipo) {
        case 'estado':
          setEstado(msg.estado)
          setRanking(msg.ranking || [])
          setJugadores(msg.jugadores || [])
          if (msg.estado === 'terminado') {
            guardarJuego(null)
          }
          if (msg.pregunta) aplicarPregunta(msg.pregunta)
          else {
            setPregunta(null)
            setDeadline(null)
            setCierre(null)
          }
          break
        case 'jugador_unido':
          setJugadores((prev) =>
            prev.some((j) => j.apodo === msg.apodo)
              ? prev.map((j) => (j.apodo === msg.apodo ? { ...j, conectado: true } : j))
              : [...prev, { apodo: msg.apodo, conectado: true }]
          )
          break
        case 'jugador_salio':
          setJugadores((prev) => prev.map((j) => (j.apodo === msg.apodo ? { ...j, conectado: false } : j)))
          break
        case 'jugadores':
          setJugadores(msg.jugadores || [])
          break
        case 'jugador_respondio':
          setRespondieron((prev) => (prev.includes(msg.apodo) ? prev : [...prev, msg.apodo]))
          break
        case 'pregunta':
          setEstado('en_curso')
          aplicarPregunta(msg)
          break
        case 'ranking':
          setRanking(msg.jugadores || [])
          if (msg.terminada) {
            setEstado('terminado')
            setDeadline(null)
            setConfirmarTerminar(false)
            if (typeof msg.resultados_guardados === 'number') setGuardados(msg.resultados_guardados)
            cerradoRef.current = true
            guardarJuego(null)
          } else if (msg.correcta_index !== undefined) {
            setCierre({ correcta_index: msg.correcta_index, pregunta_index: msg.pregunta_index })
            setDeadline(null)
          }
          break
        case 'error': {
          const texto = msg.mensaje || 'Ocurrió un error.'
          ultimoErrorRef.current = texto
          setErrorMsg(texto)
          setConfirmarTerminar(false)
          cerradoRef.current = true
          guardarJuego(null)
          break
        }
        default:
          break
      }
    },
    [aplicarPregunta]
  )

  useEffect(() => {
    cerradoRef.current = false
    intentosRef.current = 0
    ultimoErrorRef.current = ''

    function conectar() {
      const ws = new WebSocket(`${WS_BASE}/ws/juegos/${encodeURIComponent(pin)}/host?token=${encodeURIComponent(sesion.token)}`)
      wsRef.current = ws
      ws.onopen = () => {
        intentosRef.current = 0
        setConectado(true)
        setErrorMsg('')
      }
      ws.onmessage = (event) => {
        try {
          manejarMensaje(JSON.parse(event.data))
        } catch (error) {
          console.warn('Mensaje inválido del servidor:', error)
        }
      }
      ws.onclose = (event) => {
        if (wsRef.current !== ws) return
        setConectado(false)
        if (event.code === 1008) {
          guardarJuego(null)
          if (!ultimoErrorRef.current || /no autorizado|sesi[oó]n/i.test(ultimoErrorRef.current)) {
            onSesionExpirada?.()
          }
          return
        }
        if (cerradoRef.current || event.code === 1000) return
        if (intentosRef.current >= MAX_REINTENTOS) {
          setErrorMsg('Se perdió la conexión con la partida. Recarga la página para reintentar.')
          return
        }
        const espera = BACKOFF_MS[Math.min(intentosRef.current, BACKOFF_MS.length - 1)]
        intentosRef.current += 1
        timerRef.current = setTimeout(() => {
          if (!cerradoRef.current) conectar()
        }, espera)
      }
    }

    conectar()
    return () => {
      cerradoRef.current = true
      clearTimeout(timerRef.current)
      if (wsRef.current) wsRef.current.close()
    }
  }, [pin, sesion.token, manejarMensaje, onSesionExpirada])

  function enviar(tipo) {
    const ws = wsRef.current
    if (ws && ws.readyState === WebSocket.OPEN) {
      ws.send(JSON.stringify({ tipo }))
      if (tipo === 'siguiente_pregunta') {
        setEstado('en_curso')
        setCierre(null)
        setRespondieron([])
        setConfirmarTerminar(false)
      }
      if (tipo === 'terminar') {
        setConfirmarTerminar(false)
      }
    }
  }

  const segundos = useCuentaRegresiva(deadline)
  const ultimaCerrada = !!cierre && pregunta && pregunta.index + 1 >= pregunta.total
  const conectados = jugadores.filter((j) => j.conectado)
  const ordenado = [...ranking].sort((a, b) => b.puntaje - a.puntaje)

  return (
    <div className="flex flex-col gap-6">
      <Card bodyClassName="p-6">
        <div className="flex flex-wrap items-center justify-between gap-6">
          <div>
            <p className="text-xs font-medium text-ink-muted uppercase tracking-wide">PIN de la partida</p>
            <div className="flex items-center gap-3 mt-1">
              <p className="font-display text-5xl md:text-6xl font-medium text-ink tracking-widest tnum leading-none">{pin}</p>
              <CopyButton texto={pin} label="Copiar PIN de la partida" />
            </div>
          </div>
          <div className="flex flex-col gap-1.5 min-w-0 max-w-full">
            <p className="text-xs font-medium text-ink-muted uppercase tracking-wide">Enlace para estudiantes</p>
            <div className="flex flex-wrap items-center gap-2">
              <code className="bg-paper border border-line rounded-lg px-3 py-2 text-xs text-ink break-all select-all">
                {enlace}
              </code>
              <CopyButton texto={enlace} label="Copiar enlace de la partida" className="shrink-0" />
            </div>
          </div>
        </div>

        {!conectado && !errorMsg && !terminado && (
          <p className="text-sm text-ochre-700 flex items-center gap-2">
            <WifiOff size={15} />
            Conectando con la partida...
          </p>
        )}
        {errorMsg && <Notice tone="danger">{errorMsg}</Notice>}

        <div className="flex flex-wrap items-center gap-2.5">
          {!terminado && estado === 'esperando' && (
            <Button size="lg" onClick={() => enviar('siguiente_pregunta')} disabled={!conectado || conectados.length === 0}>
              <Play size={15} />
              Empezar
            </Button>
          )}
          {!terminado && estado === 'en_curso' && !ultimaCerrada && (
            <Button size="lg" onClick={() => enviar('siguiente_pregunta')} disabled={!conectado}>
              <SkipForward size={15} />
              {cierre ? 'Siguiente pregunta' : 'Cerrar y pasar a la siguiente'}
            </Button>
          )}
          {!terminado &&
            (ultimaCerrada ? (
              <Button size="lg" variant="primary" onClick={() => enviar('terminar')} disabled={!conectado}>
                <Square size={15} />
                Ver resultados finales
              </Button>
            ) : confirmarTerminar ? (
              <span className="inline-flex flex-wrap items-center gap-2 rounded-lg border border-danger/30 bg-danger-50 px-3 py-1.5">
                <span className="text-xs font-medium text-danger-700">¿Terminar partida ahora?</span>
                <Button size="sm" variant="danger" onClick={() => enviar('terminar')} disabled={!conectado}>
                  Sí, terminar
                </Button>
                <Button size="sm" variant="secondary" onClick={() => setConfirmarTerminar(false)}>
                  Cancelar
                </Button>
              </span>
            ) : (
              <Button size="lg" variant="danger" onClick={() => setConfirmarTerminar(true)} disabled={!conectado}>
                <Square size={15} />
                Terminar
              </Button>
            ))}
          {(terminado || errorMsg) && (
            <Button size="lg" onClick={onNueva}>
              Crear otra partida
            </Button>
          )}
          {terminado && (
            <Button size="lg" variant="secondary" onClick={onVerHistorial}>
              Ver en historial
            </Button>
          )}
        </div>
        {terminado && guardados !== null && (
          <Notice tone="success">
            {plural(guardados, 'resultado guardado', 'resultados guardados')} en el historial.
          </Notice>
        )}
        {!terminado && estado === 'esperando' && conectados.length === 0 && (
          <p className="text-xs text-ink-muted">Espera a que se una al menos un estudiante para empezar.</p>
        )}
      </Card>

      {!pregunta && estado === 'en_curso' && !terminado && (
        <Card bodyClassName="p-6">
          <div className="flex items-center justify-between text-sm text-ink-muted">
            <span>
              {cierre ? `Pregunta ${cierre.pregunta_index + 1} cerrada. ` : 'Cargando pregunta en curso... '}
              {cierre && `La opción correcta era la ${LETRAS_OPCION[cierre.correcta_index] || cierre.correcta_index + 1}.`}
            </span>
            {!cierre && (
              <span className="flex items-center gap-1.5 tnum">
                <CheckCircle2 size={15} />
                {respondieron.length} / {conectados.length} respondieron
              </span>
            )}
          </div>
        </Card>
      )}

      {pregunta && !terminado && (
        <Card bodyClassName="p-6">
          <div className="flex flex-wrap items-center justify-between gap-2 text-sm text-ink-muted">
            <span className="tnum font-medium">
              Pregunta {pregunta.index + 1} de {pregunta.total}
            </span>
            <span className="flex items-center gap-4">
              <span className="flex items-center gap-1.5 tnum">
                <CheckCircle2 size={15} />
                {respondieron.length} / {conectados.length} respondieron
              </span>
              {!cierre && segundos !== null && (
                <span className="flex items-center gap-1.5 font-display text-xl text-clay-600 tnum">
                  <Clock size={16} />
                  {segundos}s
                </span>
              )}
            </span>
          </div>
          {!cierre && segundos !== null && pregunta.tiempo_limite > 0 && (
            <div className="h-1 w-full bg-line rounded-full overflow-hidden">
              <div
                className="h-full bg-clay-500 transition-[width] duration-300 ease-linear"
                style={{ width: `${Math.min(100, (segundos / pregunta.tiempo_limite) * 100)}%` }}
              />
            </div>
          )}
          <h3 className="font-display text-2xl md:text-3xl text-ink leading-snug">{pregunta.pregunta}</h3>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            {pregunta.opciones.map((opcion, i) => {
              const esCorrecta = cierre && i === cierre.correcta_index
              const o = OPCIONES_JUEGO[i % 4]
              const Icon = o.Icon
              const estilo = cierre && !esCorrecta ? 'bg-line-strong text-ink-muted' : `${o.bg} ${o.text}`
              return (
                <div
                  key={i}
                  className={`${estilo} rounded-lg px-4 py-3.5 text-base font-semibold flex items-center gap-3 ${
                    esCorrecta ? 'ring-2 ring-ink ring-offset-2 ring-offset-surface' : ''
                  }`}
                >
                  <Icon size={16} className="shrink-0" fill="currentColor" aria-hidden="true" />
                  <span className="flex-1">
                    <span className="opacity-80 mr-1.5">{LETRAS_OPCION[i] || i + 1}.</span>
                    {opcion}
                  </span>
                  {esCorrecta && <CheckCircle2 size={18} className="shrink-0" />}
                </div>
              )
            })}
          </div>
        </Card>
      )}

      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
        <Card title={`Jugadores (${conectados.length} conectados de ${jugadores.length})`} icon={Users}>
          {jugadores.length === 0 ? (
            <EmptyState>Todavía no se unió nadie.</EmptyState>
          ) : (
            <ul className="divide-y divide-line text-sm -my-2">
              {jugadores.map((j) => (
                <li key={j.apodo} className="py-2.5 flex items-center gap-2.5">
                  <span className={`w-2 h-2 rounded-full ${j.conectado ? 'bg-moss-500' : 'bg-line-strong'}`} />
                  <span className="flex-1 truncate">{j.apodo}</span>
                  <span className="text-xs text-ink-muted">{j.conectado ? 'Conectado' : 'Desconectado'}</span>
                </li>
              ))}
            </ul>
          )}
        </Card>

        <Card title={terminado ? 'Resultados finales' : 'Ranking'} icon={Trophy}>
          {ordenado.length === 0 ? (
            <EmptyState>El ranking aparece después de la primera pregunta.</EmptyState>
          ) : (
            <Table>
              <THead>
                <Th>#</Th>
                <Th>Apodo</Th>
                <Th align="right">Puntaje</Th>
              </THead>
              <TBody>
                {ordenado.map((j, i) => (
                  <Tr key={j.apodo}>
                    <Td numeric>{i + 1}</Td>
                    <Td>{j.apodo}</Td>
                    <Td align="right" numeric className="font-medium">
                      {j.puntaje}
                    </Td>
                  </Tr>
                ))}
              </TBody>
            </Table>
          )}
        </Card>
      </div>
    </div>
  )
}

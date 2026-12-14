import { useCallback, useEffect, useRef, useState } from 'react'
import { Copy, Play, SkipForward, Square, Users, Clock, CheckCircle2, WifiOff, Trophy } from 'lucide-react'
import { API_BASE, WS_BASE, fetchConSesion, mensajeDeError } from '../api.js'
import { useCuentaRegresiva, OPCIONES_JUEGO, LETRAS_OPCION } from '../hooks.js'
import Spinner from './Spinner.jsx'
import CursoSelect, { useCursoFiltro } from './CursoSelect.jsx'
import { Button, Card, EmptyState, Field, Input, Notice, Select, Table, THead, Th, TBody, Tr, Td } from './ui'

const BACKOFF_MS = [1000, 2000, 4000, 8000, 10000]
const MAX_REINTENTOS = 8
const PIN_STORAGE = 'juegoHostActual'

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

export default function JuegoEnVivoTab({ sesion, onSesionExpirada, onVerHistorial }) {
  const [juego, setJuego] = useState(cargarJuegoGuardado) // { pin, link }
  const [cuestionarios, setCuestionarios] = useState(null)
  const [cuestionarioId, setCuestionarioId] = useState('')
  const [tiempo, setTiempo] = useState('20')
  const [invitados, setInvitados] = useState(false)
  const [creando, setCreando] = useState(false)
  const [msg, setMsg] = useState(null)
  const { cursos, cursoId, setCursoId } = useCursoFiltro(sesion, onSesionExpirada)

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
        setCuestionarioId((actual) => actual || (data[0] ? String(data[0].id) : ''))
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
  }, [juego, sesion.token, onSesionExpirada])

  async function crearJuego(event) {
    event.preventDefault()
    const segundos = parseInt(tiempo, 10)
    if (!cuestionarioId) {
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
            cuestionario_id: Number(cuestionarioId),
            tiempo_por_pregunta: segundos,
            permitir_invitados: invitados,
            ...(cursoId ? { curso_id: Number(cursoId) } : {}),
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
  }

  if (!juego) {
    return (
      <Card
        title="Nueva partida en vivo"
        description="Elige un cuestionario, comparte el PIN o el enlace con tus estudiantes y maneja las preguntas desde aquí."
      >
        {cuestionarios === null && <Spinner label="Cargando cuestionarios..." />}
        {cuestionarios && cuestionarios.length === 0 && (
          <EmptyState title="No hay cuestionarios disponibles">
            Crea uno en la sección Cuestionarios para poder iniciar una partida.
          </EmptyState>
        )}
        {cuestionarios && cuestionarios.length > 0 && (
          <form onSubmit={crearJuego} className="flex flex-col gap-4 max-w-md">
            <Field label="Cuestionario">
              <Select value={cuestionarioId} onChange={(event) => setCuestionarioId(event.target.value)}>
                {cuestionarios.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.titulo} ({c.total_preguntas} {c.total_preguntas === 1 ? 'pregunta' : 'preguntas'})
                  </option>
                ))}
              </Select>
            </Field>
            <CursoSelect
              cursos={cursos}
              value={cursoId}
              onChange={setCursoId}
              label="Curso (opcional)"
              todos="Sin curso"
              help="Solo podrán unirse los estudiantes matriculados."
            />
            <Field label="Tiempo por pregunta (segundos)">
              <Input
                type="number"
                min="5"
                max="120"
                value={tiempo}
                onChange={(event) => setTiempo(event.target.value)}
                className="!w-32"
              />
            </Field>
            <div className="flex flex-col gap-1">
              <label className="flex items-center gap-2 text-sm font-medium text-ink">
                <input
                  type="checkbox"
                  checked={invitados}
                  onChange={(event) => setInvitados(event.target.checked)}
                  className="accent-moss-500"
                />
                Permitir invitados
              </label>
              <p className="text-xs text-ink-muted">Los invitados no se evalúan: su resultado no se guarda en ningún progreso.</p>
            </div>
            <Button type="submit" size="lg" disabled={creando}>
              {creando ? 'Creando...' : 'Crear partida'}
            </Button>
          </form>
        )}
        {msg && <Notice tone={msg.ok ? 'success' : 'danger'}>{msg.texto}</Notice>}
      </Card>
    )
  }

  return <ConsolaHost juego={juego} sesion={sesion} onNueva={nuevaPartida} onVerHistorial={onVerHistorial} />
}

function ConsolaHost({ juego, sesion, onNueva, onVerHistorial }) {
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
  const [copiado, setCopiado] = useState(false)
  const [guardados, setGuardados] = useState(null)

  const wsRef = useRef(null)
  const timerRef = useRef(null)
  const intentosRef = useRef(0)
  const cerradoRef = useRef(false)

  const aplicarPregunta = useCallback((p) => {
    setPregunta(p)
    setCierre(null)
    setRespondieron([])
    setDeadline(Date.now() + (p.tiempo_restante ?? p.tiempo_limite) * 1000)
  }, [])

  const manejarMensaje = useCallback(
    (msg) => {
      switch (msg.tipo) {
        case 'estado':
          setEstado(msg.estado)
          setRanking(msg.ranking || [])
          setJugadores(msg.jugadores || [])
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
            if (typeof msg.resultados_guardados === 'number') setGuardados(msg.resultados_guardados)
            cerradoRef.current = true
          } else if (msg.correcta_index !== undefined) {
            setCierre({ correcta_index: msg.correcta_index, pregunta_index: msg.pregunta_index })
            setDeadline(null)
          }
          break
        case 'error':
          setErrorMsg(msg.mensaje || 'Ocurrió un error.')
          cerradoRef.current = true
          break
        default:
          break
      }
    },
    [aplicarPregunta]
  )

  useEffect(() => {
    cerradoRef.current = false
    intentosRef.current = 0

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
        if (cerradoRef.current || event.code === 1008 || event.code === 1000) return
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
  }, [pin, sesion.token, manejarMensaje])

  function enviar(tipo) {
    const ws = wsRef.current
    if (ws && ws.readyState === WebSocket.OPEN) {
      ws.send(JSON.stringify({ tipo }))
      if (tipo === 'siguiente_pregunta') {
        // El backend no le reenvía la pregunta al host: reflejamos el avance localmente.
        setEstado('en_curso')
        setCierre(null)
        setRespondieron([])
      }
    }
  }

  async function copiarEnlace() {
    try {
      await navigator.clipboard.writeText(enlace)
      setCopiado(true)
      setTimeout(() => setCopiado(false), 2000)
    } catch {
      setCopiado(false)
    }
  }

  const segundos = useCuentaRegresiva(deadline)
  const terminado = estado === 'terminado'
  const ultimaCerrada = !!cierre && pregunta && pregunta.index + 1 >= pregunta.total
  const conectados = jugadores.filter((j) => j.conectado)
  const ordenado = [...ranking].sort((a, b) => b.puntaje - a.puntaje)

  return (
    <div className="flex flex-col gap-6">
      <Card bodyClassName="p-6">
        <div className="flex flex-wrap items-center justify-between gap-6">
          <div>
            <p className="text-xs font-medium text-ink-muted uppercase tracking-wide">PIN de la partida</p>
            <p className="font-display text-6xl font-medium text-ink tracking-widest tnum mt-1">{pin}</p>
          </div>
          <div className="flex flex-col gap-1.5 min-w-0 max-w-full">
            <p className="text-xs font-medium text-ink-muted uppercase tracking-wide">Enlace para estudiantes</p>
            <div className="flex items-center gap-2">
              <code className="bg-paper border border-line rounded-lg px-3 py-2 text-xs text-ink break-all select-all">
                {enlace}
              </code>
              <Button variant="secondary" size="sm" onClick={copiarEnlace} className="shrink-0">
                <Copy size={13} />
                {copiado ? 'Copiado' : 'Copiar'}
              </Button>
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

        <div className="flex flex-wrap gap-2.5">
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
          {!terminado && (
            <Button
              size="lg"
              variant={ultimaCerrada ? 'primary' : 'danger'}
              onClick={() => enviar('terminar')}
              disabled={!conectado}
            >
              <Square size={15} />
              {ultimaCerrada ? 'Ver resultados finales' : 'Terminar'}
            </Button>
          )}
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
            {guardados} {guardados === 1 ? 'resultado guardado' : 'resultados guardados'} en el historial.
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
              {cierre ? `Pregunta ${cierre.pregunta_index + 1} cerrada. ` : 'Pregunta en curso. '}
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
          <div className="flex items-center justify-between text-sm text-ink-muted">
            <span className="tnum">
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
            <div className="h-0.5 w-full bg-line rounded-full overflow-hidden -mt-3">
              <div
                className="h-full bg-clay-500 transition-[width] duration-300 ease-linear"
                style={{ width: `${Math.min(100, (segundos / pregunta.tiempo_limite) * 100)}%` }}
              />
            </div>
          )}
          <h3 className="font-display text-2xl text-ink">{pregunta.pregunta}</h3>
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
                    <span className="sr-only">{LETRAS_OPCION[i] || i + 1}: </span>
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

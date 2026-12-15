import { useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react'
import { ArrowLeft, CheckCircle2, LogOut, UserPlus, WifiOff, XCircle } from 'lucide-react'
import { API_BASE, WS_BASE, guardarJugadorToken, obtenerJugadorToken } from '../api.js'
import { LETRAS_OPCION, OPCIONES_JUEGO, useCuentaRegresiva } from '../hooks.js'
import {
  animate,
  animateCountUp,
  celebrateBurst,
  createTimeline,
  DURATION,
  EASE,
  popElement,
  prefersReducedMotion,
  shakeElement,
  stagger,
  useEntrance,
  useStagger,
  utils,
} from '../motion.js'
import AuthCard from './AuthCard.jsx'
import PinJoin from './PinJoin.jsx'
import Spinner from './Spinner.jsx'
import { Button, Field, Input, Notice } from './ui'

const BACKOFF_MS = [1000, 2000, 4000, 8000, 10000]
const MAX_REINTENTOS = 8

function limpiarJugadorToken(pin) {
  try {
    sessionStorage.removeItem(`jugadorToken:${pin}`)
  } catch {
    // ignore
  }
}

function FaseStage({ children, className = 'w-full flex flex-col items-center' }) {
  const ref = useRef(null)
  useEntrance(ref, { y: 12, duration: DURATION.normal, ease: EASE.out }, [])
  return (
    <div ref={ref} className={className}>
      {children}
    </div>
  )
}

export default function JuegoJugador({ pin, sesion, onSesion, onLogout }) {
  // cargando | no_existe | terminada | formulario | conectando | jugando
  const [fase, setFase] = useState('cargando')
  const [info, setInfo] = useState(null) // { titulo, permitir_invitados, curso_nombre }
  const [apodo, setApodo] = useState('')
  const [apodoConfirmado, setApodoConfirmado] = useState('')
  const [identificado, setIdentificado] = useState(false)
  const [errorForm, setErrorForm] = useState('')
  const [reconectando, setReconectando] = useState(false)

  const [estado, setEstado] = useState('esperando')
  const [pregunta, setPregunta] = useState(null)
  const [deadline, setDeadline] = useState(null)
  const [respondio, setRespondio] = useState(false)
  const [miOpcion, setMiOpcion] = useState(null)
  const [cierre, setCierre] = useState(null) // { correcta_index, pregunta_index }
  const [ranking, setRanking] = useState([])
  const [terminada, setTerminada] = useState(false)

  const wsRef = useRef(null)
  const timerRef = useRef(null)
  const intentosRef = useRef(0)
  const cerradoRef = useRef(false) // true = no reconectar (unmount, 1008 o fin de partida)
  const autoReconexionRef = useRef(false)
  const datosRef = useRef({ apodo: '', token: null })

  const esEstudiante = sesion?.role === 'estudiante'

  // Con sesión de estudiante, el apodo se prellena con la primera palabra del nombre.
  useEffect(() => {
    if (esEstudiante && sesion.nombre) {
      setApodo((actual) => actual || sesion.nombre.trim().split(/\s+/)[0].slice(0, 20))
    }
  }, [esEstudiante, sesion?.nombre])

  const aplicarPregunta = useCallback((p) => {
    setPregunta(p)
    setCierre(null)
    setRespondio(!!p.ya_respondio)
    setMiOpcion(null)
    const segundos = p.tiempo_restante ?? p.tiempo_limite
    setDeadline(Date.now() + segundos * 1000)
  }, [])

  const manejarMensaje = useCallback(
    (msg) => {
      switch (msg.tipo) {
        case 'bienvenida': {
          autoReconexionRef.current = false
          guardarJugadorToken(pin, msg.jugador_token)
          const nombreFinal = msg.apodo || datosRef.current.apodo
          datosRef.current.apodo = nombreFinal
          setApodoConfirmado(nombreFinal)
          intentosRef.current = 0
          setReconectando(false)
          setErrorForm('')
          setFase('jugando')
          break
        }
        case 'estado':
          setEstado(msg.estado)
          setRanking(msg.ranking || [])
          if (msg.estado === 'terminado') {
            setTerminada(true)
            limpiarJugadorToken(pin)
          }
          if (msg.pregunta) aplicarPregunta(msg.pregunta)
          else {
            setPregunta(null)
            setCierre(null)
            setDeadline(null)
          }
          break
        case 'pregunta':
          setEstado('en_curso')
          aplicarPregunta(msg)
          break
        case 'ranking':
          setRanking(msg.jugadores || [])
          if (msg.terminada) {
            setTerminada(true)
            setEstado('terminado')
            setDeadline(null)
            cerradoRef.current = true
            limpiarJugadorToken(pin)
          } else if (msg.correcta_index !== undefined) {
            setCierre({ correcta_index: msg.correcta_index, pregunta_index: msg.pregunta_index })
            setDeadline(null)
          }
          break
        case 'error':
          cerradoRef.current = true
          if (autoReconexionRef.current) {
            autoReconexionRef.current = false
            limpiarJugadorToken(pin)
            setFase('formulario')
          } else {
            setErrorForm(msg.mensaje || 'Ocurrió un error.')
          }
          break
        default:
          break
      }
    },
    [pin, aplicarPregunta]
  )

  const conectar = useCallback(() => {
    const { apodo: apodoActual, token: tokenSesion } = datosRef.current
    const ws = new WebSocket(`${WS_BASE}/ws/juegos/${encodeURIComponent(pin)}/jugador`)
    wsRef.current = ws

    ws.onopen = () => {
      const primer = { apodo: apodoActual }
      const token = obtenerJugadorToken(pin)
      if (token) primer.jugador_token = token
      if (tokenSesion) primer.token = tokenSesion
      ws.send(JSON.stringify(primer))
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
      if (cerradoRef.current || event.code === 1008 || event.code === 1000) {
        setReconectando(false)
        if (autoReconexionRef.current) {
          autoReconexionRef.current = false
          limpiarJugadorToken(pin)
        }
        setFase((faseActual) => (faseActual === 'conectando' ? 'formulario' : faseActual))
        return
      }
      // Cierre inesperado: reconectar solo si ya estábamos dentro (hay token).
      if (!obtenerJugadorToken(pin) || intentosRef.current >= MAX_REINTENTOS) {
        setReconectando(false)
        setErrorForm('Se perdió la conexión con la partida.')
        setFase((faseActual) => (faseActual === 'conectando' ? 'formulario' : 'jugando'))
        return
      }
      setReconectando(true)
      const espera = BACKOFF_MS[Math.min(intentosRef.current, BACKOFF_MS.length - 1)]
      intentosRef.current += 1
      timerRef.current = setTimeout(() => {
        if (!cerradoRef.current) conectar()
      }, espera)
    }
  }, [pin, manejarMensaje])

  useEffect(() => {
    cerradoRef.current = false
    let cancelado = false
    async function verificar() {
      try {
        const response = await fetch(`${API_BASE}/juegos/${encodeURIComponent(pin)}`)
        if (!response.ok) throw new Error()
        const data = await response.json()
        if (cancelado) return
        setInfo({
          titulo: data.titulo || '',
          permitir_invitados: !!data.permitir_invitados,
          curso_nombre: data.curso_nombre || '',
        })
        if (!data.existe) {
          limpiarJugadorToken(pin)
          setFase('no_existe')
        } else if (data.estado === 'terminado') {
          limpiarJugadorToken(pin)
          setFase('terminada')
        } else if (obtenerJugadorToken(pin)) {
          // Intento automático de reconexión tras recarga de página.
          autoReconexionRef.current = true
          const token = sesion?.role === 'estudiante' ? sesion.token : null
          setIdentificado(!!token)
          datosRef.current = { apodo: '', token }
          setFase('conectando')
          conectar()
        } else {
          setFase('formulario')
        }
      } catch {
        if (!cancelado) {
          setErrorForm('No pudimos conectarnos con el servidor. Prueba de nuevo en unos segundos.')
          setFase('formulario')
        }
      }
    }
    verificar()
    return () => {
      cancelado = true
      cerradoRef.current = true
      clearTimeout(timerRef.current)
      if (wsRef.current) wsRef.current.close()
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pin])

  function unirse(comoInvitado) {
    const apodoLimpio = apodo.trim()
    if (!apodoLimpio) {
      setErrorForm('Elige un apodo para entrar.')
      return
    }
    setErrorForm('')
    autoReconexionRef.current = false
    const token = !comoInvitado && esEstudiante ? sesion.token : null
    setIdentificado(!!token)
    datosRef.current = { apodo: apodoLimpio, token }
    setApodoConfirmado(apodoLimpio)
    cerradoRef.current = false
    intentosRef.current = 0
    setFase('conectando')
    conectar()
  }

  const responder = useCallback(
    (opcionIndex) => {
      const ws = wsRef.current
      if (respondio || cierre || !ws || ws.readyState !== WebSocket.OPEN) return
      ws.send(JSON.stringify({ tipo: 'responder', opcion_index: opcionIndex }))
      setRespondio(true)
      setMiOpcion(opcionIndex)
    },
    [respondio, cierre]
  )

  const sesionExpiradaEnError = esEstudiante && /sesi[oó]n|inicia sesi[oó]n|expir/i.test(errorForm)

  return (
    <div className="min-h-screen bg-paper text-ink flex flex-col">
      <header className="px-5 md:px-8 py-4 flex items-center justify-between border-b border-line bg-surface">
        <a
          href="/"
          className="rounded-md focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-moss-300"
        >
          <p className="font-display text-lg font-medium tracking-tight leading-tight text-ink hover:text-moss-700 transition-colors">
            Agente Educativo
          </p>
          <p className="text-xs text-ink-muted">Plataforma educativa · ULEAM</p>
        </a>
        <div className="text-right">
          {info?.titulo && <p className="text-xs text-ink-muted max-w-48 truncate mb-0.5">{info.titulo}</p>}
          <p className="text-xs font-medium text-ink-muted uppercase tracking-wide">PIN</p>
          <p className="font-display text-2xl font-medium tracking-widest tnum leading-none">{pin}</p>
        </div>
      </header>

      {reconectando && (
        <div role="status" className="bg-ochre-50 border-b border-ochre/40 text-ochre-700 text-sm px-4 py-2 flex items-center justify-center gap-2">
          <WifiOff size={16} />
          Se cortó la conexión. Reconectando...
        </div>
      )}

      {fase === 'jugando' && errorForm && (
        <div role="alert" className="bg-danger-50 border-b border-danger/30 text-danger-700 text-sm px-4 py-2 text-center">
          {errorForm}
        </div>
      )}

      <main className="flex-1 flex flex-col items-center justify-center px-5 py-8 md:py-12">
        {fase === 'cargando' && <Spinner label="Buscando la partida..." size="lg" />}

        {fase === 'no_existe' && (
          <FaseStage key="no_existe">
            <MensajeConAcciones
              titulo="Esa partida no existe"
              texto="Revisa el PIN o pídele el enlace de nuevo a tu docente."
            />
          </FaseStage>
        )}

        {fase === 'terminada' && (
          <FaseStage key="terminada">
            <MensajeConAcciones
              titulo="Esta partida ya terminó"
              texto="Pide a tu docente que inicie una nueva partida o prueba con otro PIN."
            />
          </FaseStage>
        )}

        {(fase === 'formulario' || fase === 'conectando') && (
          <FaseStage key="formulario">
            <div className="w-full max-w-sm flex flex-col gap-5">
            <div className="text-center">
              <p className="text-xs font-medium text-clay-600 uppercase tracking-wide mb-1.5">Partida en vivo</p>
              <h1 className="font-display text-2xl font-medium tracking-tight">{info?.titulo || 'Entra a la partida'}</h1>
              {info?.curso_nombre && (
                <p className="text-sm text-ink-muted mt-1.5">
                  Curso: <span className="font-medium text-ink">{info.curso_nombre}</span>
                  {!esEstudiante && !info?.permitir_invitados && ' · solo para estudiantes matriculados'}
                </p>
              )}
            </div>

            {esEstudiante && (
              <form
                onSubmit={(event) => {
                  event.preventDefault()
                  unirse(false)
                }}
                className="bg-surface border border-line rounded-lg p-6 flex flex-col gap-4"
              >
                <p className="text-sm text-ink-muted">
                  Entras como <span className="font-medium text-ink">{sesion.nombre || sesion.username}</span>. Tu resultado se
                  guardará en tu progreso.
                </p>
                <Field label="Apodo">
                  <Input
                    type="text"
                    maxLength={20}
                    value={apodo}
                    onChange={(event) => setApodo(event.target.value)}
                    placeholder="Cómo quieres aparecer"
                    autoFocus
                  />
                </Field>
                {errorForm && (
                  <Notice tone="danger">
                    <p>{errorForm}</p>
                    {/matriculado/i.test(errorForm) && (
                      <span className="block mt-1">
                        Únete al curso con su código desde{' '}
                        <a href="/?tab=cursos" className="underline font-medium">
                          Mis cursos
                        </a>
                        .
                      </span>
                    )}
                    {sesionExpiradaEnError && onLogout && (
                      <div className="mt-2">
                        <Button
                          variant="secondary"
                          size="sm"
                          onClick={async () => {
                            await onLogout()
                            setErrorForm('')
                          }}
                        >
                          <LogOut size={13} />
                          Cerrar sesión e ingresar de nuevo
                        </Button>
                      </div>
                    )}
                  </Notice>
                )}
                <Button type="submit" size="lg" disabled={fase === 'conectando'}>
                  {fase === 'conectando' ? 'Entrando...' : 'Entrar'}
                </Button>
              </form>
            )}

            {!esEstudiante && (
              <>
                {sesion && (
                  <Notice tone="warning">
                    <div className="flex flex-col gap-2.5">
                      <p>
                        Tu sesión es de {sesion.role === 'admin' ? 'administrador' : 'docente'}, y esa cuenta no puede jugar.
                        Usa una cuenta de estudiante{info?.permitir_invitados ? ' o entra como invitado' : ''}.
                      </p>
                      <div>
                        <Button variant="secondary" size="sm" onClick={() => window.location.assign('/?tab=panel')}>
                          <ArrowLeft size={13} />
                          Volver a mi panel
                        </Button>
                      </div>
                    </div>
                  </Notice>
                )}
                {!sesion && (
                  <>
                    <p className="text-sm text-ink-muted text-center">
                      Inicia sesión o crea una cuenta para que tu resultado se guarde en tu progreso.
                    </p>
                    <AuthCard onSesion={onSesion} />
                  </>
                )}

                {info?.permitir_invitados && (
                  <form
                    onSubmit={(event) => {
                      event.preventDefault()
                      unirse(true)
                    }}
                    className="bg-surface border border-line rounded-lg p-6 flex flex-col gap-4"
                  >
                    <Field label="Apodo para entrar como invitado">
                      <Input
                        type="text"
                        maxLength={20}
                        value={apodo}
                        onChange={(event) => setApodo(event.target.value)}
                        placeholder="Cómo quieres aparecer"
                      />
                    </Field>
                    {errorForm && <Notice tone="danger">{errorForm}</Notice>}
                    <Button type="submit" variant="secondary" size="lg" disabled={fase === 'conectando'}>
                      {fase === 'conectando' ? 'Entrando...' : 'Entrar como invitado'}
                    </Button>
                    <p className="text-xs text-ink-muted text-center -mt-1">
                      Como invitado, tu resultado no se guarda en tu progreso.
                    </p>
                  </form>
                )}
                {!info?.permitir_invitados && errorForm && <Notice tone="danger">{errorForm}</Notice>}
              </>
            )}
            </div>
          </FaseStage>
        )}

        {fase === 'jugando' && (
          <FaseStage key="jugando">
            <Partida
              apodo={apodoConfirmado || datosRef.current.apodo}
              estado={estado}
              pregunta={pregunta}
              deadline={deadline}
              respondio={respondio}
              miOpcion={miOpcion}
              cierre={cierre}
              ranking={ranking}
              terminada={terminada}
              identificado={identificado}
              errorMsg={errorForm}
              onResponder={responder}
            />
          </FaseStage>
        )}
      </main>
    </div>
  )
}

function MensajeConAcciones({ titulo, texto }) {
  const [mostrarPin, setMostrarPin] = useState(false)
  return (
    <div className="bg-surface border border-line rounded-lg p-8 text-center max-w-md w-full flex flex-col items-center gap-4">
      <div>
        <h1 className="font-display text-2xl font-medium mb-2">{titulo}</h1>
        <p className="text-sm text-ink-muted">{texto}</p>
      </div>
      {mostrarPin ? (
        <div className="w-full pt-1">
          <PinJoin size="md" />
        </div>
      ) : (
        <div className="flex flex-wrap justify-center gap-2.5 pt-1">
          <Button onClick={() => setMostrarPin(true)}>Probar otro PIN</Button>
          <Button variant="secondary" onClick={() => window.location.assign('/')}>
            <ArrowLeft size={14} />
            Volver al inicio
          </Button>
        </div>
      )}
    </div>
  )
}

function JugadorCountdown({ deadline, tiempoLimite, preguntaIndex, totalPreguntas }) {
  const segundos = useCuentaRegresiva(deadline)
  const numRef = useRef(null)
  const barRef = useRef(null)
  const urgente = segundos !== null && segundos <= 5 && segundos > 0
  const tieneBarra = Boolean(deadline && tiempoLimite > 0)

  useLayoutEffect(() => {
    const bar = barRef.current
    if (!bar || !tieneBarra || prefersReducedMotion()) return undefined
    const remainingMs = Math.max(0, deadline - Date.now())
    const initialFraction = Math.min(1, Math.max(0, remainingMs / (tiempoLimite * 1000)))
    const anim = animate(bar, {
      scaleX: [initialFraction, 0],
      duration: remainingMs,
      ease: EASE.linear,
    })
    return () => {
      try {
        anim.cancel()
      } catch {
        // ignore
      }
    }
  }, [deadline, tiempoLimite, tieneBarra])

  // Under prefers-reduced-motion, keep the countdown bar synced with each second tick.
  useLayoutEffect(() => {
    const bar = barRef.current
    if (!bar || !tieneBarra || !prefersReducedMotion() || segundos === null) return
    const fraction = Math.min(1, Math.max(0, segundos / tiempoLimite))
    utils.set(bar, { scaleX: fraction })
  }, [segundos, tiempoLimite, tieneBarra])

  useEffect(() => {
    if (!urgente || !numRef.current || prefersReducedMotion()) return undefined
    const anim = animate(numRef.current, {
      scale: [1, 1.24, 1],
      duration: 320,
      ease: EASE.out,
      onComplete: utils.cleanInlineStyles,
    })
    return () => {
      try {
        anim.revert()
      } catch {
        // ignore
      }
    }
  }, [segundos, urgente])

  return (
    <div data-q-header="" className="flex flex-col gap-2">
      <div className="flex items-baseline justify-between text-sm text-ink-muted">
        <span className="tnum">
          Pregunta {preguntaIndex + 1} de {totalPreguntas}
        </span>
        {segundos !== null && (
          <span
            ref={numRef}
            className={`font-display text-2xl tnum leading-none transition-colors ${
              urgente ? 'text-danger font-semibold' : 'text-clay-600'
            }`}
          >
            {segundos}s
          </span>
        )}
      </div>
      {tieneBarra && (
        <div className="h-1 w-full bg-line rounded-full overflow-hidden">
          <div
            ref={barRef}
            style={{ transformOrigin: 'left' }}
            className={`h-full w-full transition-colors ${urgente ? 'bg-danger' : 'bg-clay-500'}`}
          />
        </div>
      )}
    </div>
  )
}

function EsperaLobby({ apodo, esperando, ranking, errorMsg }) {
  const wrapRef = useRef(null)
  const pulseRingRef = useRef(null)

  useEntrance(wrapRef, { y: 12, duration: DURATION.normal, ease: EASE.out }, [esperando])

  useLayoutEffect(() => {
    const ring = pulseRingRef.current
    if (!ring || prefersReducedMotion()) return undefined
    const anim = animate(ring, {
      scale: [1, 1.12, 1],
      opacity: [0.65, 1, 0.65],
      duration: 1800,
      loop: true,
      ease: EASE.sine,
    })
    return () => {
      try {
        anim.revert()
      } catch {
        // ignore
      }
    }
  }, [])

  return (
    <div ref={wrapRef} className="flex flex-col items-center gap-4 text-center w-full max-w-md">
      <div
        ref={pulseRingRef}
        className="inline-flex items-center gap-2 rounded-full border border-moss-200 bg-moss-50 px-3.5 py-1 text-xs font-medium text-moss-700"
      >
        <span className="w-2 h-2 rounded-full bg-moss-500" aria-hidden="true" />
        En sala
      </div>
      <p className="font-display text-3xl font-medium">Estás dentro, {apodo}</p>
      <p className="text-ink-muted text-sm">
        {esperando ? 'Esperando que el docente empiece la partida...' : 'Esperando la siguiente pregunta...'}
      </p>
      <Spinner />
      {!esperando && ranking.length > 0 && <Ranking ranking={ranking} apodo={apodo} />}
      {errorMsg && <p className="text-sm text-danger">{errorMsg}</p>}
    </div>
  )
}

function Partida({ apodo, estado, pregunta, deadline, respondio, miOpcion, cierre, ranking, terminada, identificado, errorMsg, onResponder }) {
  const cerrada = !!cierre
  const stageRef = useRef(null)
  const optionRefs = useRef([])
  const verdictRef = useRef(null)

  // Atajos de teclado 1-4 para responder durante una pregunta abierta.
  useEffect(() => {
    if (!pregunta || respondio || cerrada || terminada || estado === 'terminado') return undefined
    function onKeyDown(event) {
      if (event.metaKey || event.ctrlKey || event.altKey) return
      const tag = (event.target?.tagName || '').toLowerCase()
      if (tag === 'input' || tag === 'textarea' || tag === 'select') return
      const idx = Number(event.key) - 1
      if (Number.isInteger(idx) && idx >= 0 && idx < pregunta.opciones.length) {
        event.preventDefault()
        onResponder(idx)
      }
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [pregunta, respondio, cerrada, terminada, estado, onResponder])

  // Question reveal timeline keyed strictly on pregunta?.index.
  useLayoutEffect(() => {
    const stage = stageRef.current
    if (!pregunta || terminada || estado === 'terminado' || !stage || prefersReducedMotion()) return undefined
    const header = stage.querySelector('[data-q-header]')
    const title = stage.querySelector('[data-q-title]')
    const options = stage.querySelectorAll('[data-q-option]')
    const tl = createTimeline({
      defaults: { ease: EASE.out },
      onComplete: utils.cleanInlineStyles,
    })

    if (header) {
      tl.add(header, { opacity: [0, 1], translateY: [-6, 0], duration: DURATION.fast }, 0)
    }
    if (title) {
      tl.add(title, { opacity: [0, 1], translateY: [12, 0], scale: [0.98, 1], duration: DURATION.normal }, 60)
    }
    if (options.length) {
      tl.add(
        options,
        {
          opacity: [0, 1],
          translateY: [16, 0],
          scale: [0.96, 1],
          delay: stagger(60),
          duration: DURATION.normal,
        },
        130
      )
    }
    return () => {
      try {
        tl.revert()
      } catch {
        // ignore
      }
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pregunta?.index, terminada, estado])

  // Tactile option press spring on click or 1-4 keypress.
  useEffect(() => {
    if (miOpcion === null || cerrada || prefersReducedMotion()) return undefined
    const chosenBtn = optionRefs.current[miOpcion]
    if (!chosenBtn) return undefined
    const anim = animate(chosenBtn, {
      scale: [1, 0.94, 1.02, 1],
      duration: 300,
      ease: EASE.out,
      onComplete: utils.cleanInlineStyles,
    })
    return () => {
      try {
        anim.revert()
      } catch {
        // ignore
      }
    }
  }, [miOpcion, cerrada])

  // Cierre reveal: pop correct option, gentle shake wrong chosen option, pop verdict + confetti if acerto.
  useLayoutEffect(() => {
    if (!cerrada || prefersReducedMotion()) return undefined
    const anims = []
    const correctBtn = optionRefs.current[cierre.correcta_index]
    if (correctBtn) {
      anims.push(
        animate(correctBtn, {
          scale: [1, 1.045, 1],
          duration: 420,
          ease: 'outBack(1.7)',
          onComplete: utils.cleanInlineStyles,
        })
      )
    }
    const acertoNow = miOpcion !== null && miOpcion === cierre.correcta_index
    if (miOpcion !== null && !acertoNow) {
      const wrongBtn = optionRefs.current[miOpcion]
      const shake = shakeElement(wrongBtn, { distance: 6, duration: 380 })
      if (shake) anims.push(shake)
    }
    let cleanBurst = null
    if (verdictRef.current) {
      const pop = popElement(verdictRef.current, { fromScale: 0.78, withOpacity: true })
      if (pop) anims.push(pop)
      if (acertoNow) {
        cleanBurst = celebrateBurst(verdictRef.current, { count: 22, spreadX: 150, spreadY: 100, duration: 900 })
      }
    }
    return () => {
      anims.forEach((a) => {
        try {
          a.revert()
        } catch {
          // ignore
        }
      })
      cleanBurst?.()
    }
  }, [cerrada, cierre, miOpcion])

  if (terminada || estado === 'terminado') {
    return <ResultadoFinal ranking={ranking} apodo={apodo} identificado={identificado} />
  }

  if (!pregunta) {
    return <EsperaLobby apodo={apodo} esperando={estado === 'esperando'} ranking={ranking} errorMsg={errorMsg} />
  }

  const acerto = cerrada && miOpcion !== null && miOpcion === cierre.correcta_index
  const limite = pregunta.tiempo_limite

  return (
    <div ref={stageRef} className="flex flex-col gap-6 w-full max-w-3xl">
      {!cerrada ? (
        <JugadorCountdown
          deadline={deadline}
          tiempoLimite={limite}
          preguntaIndex={pregunta.index}
          totalPreguntas={pregunta.total}
        />
      ) : (
        <div data-q-header="" className="flex items-baseline justify-between text-sm text-ink-muted">
          <span className="tnum">
            Pregunta {pregunta.index + 1} de {pregunta.total}
          </span>
        </div>
      )}

      <h2 data-q-title="" className="font-display text-2xl md:text-4xl font-medium text-center leading-snug">
        {pregunta.pregunta}
      </h2>

      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
        {pregunta.opciones.map((opcion, i) => {
          const esCorrecta = cerrada && i === cierre.correcta_index
          const esMia = miOpcion === i
          const o = OPCIONES_JUEGO[i % 4]
          const Icon = o.Icon
          let estilo = `${o.bg} ${o.text} ${o.hover}`
          if (cerrada && !esCorrecta) estilo = 'bg-line text-ink-muted opacity-75'
          else if (!cerrada && respondio && !esMia) estilo = `${o.bg} ${o.text} opacity-40`
          return (
            <button
              key={i}
              ref={(el) => {
                optionRefs.current[i] = el
              }}
              data-q-option=""
              onClick={() => onResponder(i)}
              disabled={respondio || cerrada}
              className={`${estilo} rounded-lg px-5 py-5 text-lg font-semibold text-left flex items-center gap-3.5 transition-[color,background-color,opacity,transform] duration-200 active:scale-[0.98] disabled:active:scale-100 disabled:cursor-default focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-moss-300 focus-visible:ring-offset-2 focus-visible:ring-offset-paper ${
                esCorrecta ? 'ring-2 ring-ink ring-offset-2 ring-offset-paper' : ''
              } ${esMia && !cerrada ? 'ring-2 ring-ink ring-offset-2 ring-offset-paper' : ''}`}
            >
              <Icon size={20} className="shrink-0" fill="currentColor" aria-hidden="true" />
              <span className="flex-1">
                <span className="sr-only">{LETRAS_OPCION[i] || i + 1}: </span>
                {opcion}
              </span>
              {!respondio && !cerrada && (
                <kbd className="hidden sm:inline-flex items-center justify-center w-6 h-6 rounded bg-black/15 text-xs font-mono shrink-0">
                  {i + 1}
                </kbd>
              )}
              {esCorrecta && <CheckCircle2 size={22} className="shrink-0" />}
              {cerrada && esMia && !esCorrecta && <XCircle size={22} className="shrink-0" />}
            </button>
          )
        })}
      </div>

      {!cerrada && !respondio && (
        <p className="hidden sm:block text-center text-xs text-ink-faint">
          También puedes responder con las teclas 1 a {pregunta.opciones.length}.
        </p>
      )}

      {!cerrada && respondio && (
        <p className="text-center text-sm text-ink-muted">Respuesta enviada. Esperando al resto...</p>
      )}

      {cerrada && (
        <div className="flex flex-col gap-5 items-center">
          <p ref={verdictRef} className={`font-display text-2xl font-medium ${acerto ? 'text-moss-600' : 'text-ink'}`}>
            {miOpcion === null
              ? respondio
                ? 'Tu respuesta quedó registrada.'
                : 'No llegaste a responder.'
              : acerto
                ? 'Correcto'
                : 'Esta vez no fue.'}
          </p>
          <Ranking ranking={ranking} apodo={apodo} />
        </div>
      )}
    </div>
  )
}

function Ranking({ ranking, apodo, inicio = 0 }) {
  const listRef = useRef(null)
  const ordenado = [...ranking].sort((a, b) => b.puntaje - a.puntaje)
  const sig = ordenado.map((j) => `${j.apodo}:${j.puntaje}`).join('|')

  useStagger(listRef, '[data-rank-row]', { y: 8, step: 40, duration: DURATION.fast, ease: EASE.out }, [sig])

  return (
    <div className="bg-surface border border-line rounded-lg w-full max-w-md p-5 text-left">
      <h3 className="text-xs font-medium text-ink-muted uppercase tracking-wide mb-2">Ranking</h3>
      <ol ref={listRef} className="divide-y divide-line text-sm">
        {ordenado.map((jugador, i) => (
          <li
            key={jugador.apodo}
            data-rank-row=""
            className={`flex items-center gap-3 py-2.5 ${jugador.apodo === apodo ? 'font-semibold text-moss-700' : ''}`}
          >
            <span className="w-6 text-ink-faint tnum">{inicio + i + 1}</span>
            <span className="flex-1 truncate">{jugador.apodo}</span>
            <span className="tnum">{jugador.puntaje} pts</span>
          </li>
        ))}
      </ol>
    </div>
  )
}

function ResultadoFinal({ ranking, apodo, identificado }) {
  const [mostrarPin, setMostrarPin] = useState(false)
  const wrapRef = useRef(null)
  const ordenado = [...ranking].sort((a, b) => b.puntaje - a.puntaje)
  const podio = ordenado.slice(0, 3)
  const miPuesto = ordenado.findIndex((j) => j.apodo === apodo) + 1

  useLayoutEffect(() => {
    const wrap = wrapRef.current
    if (!wrap || prefersReducedMotion()) return undefined

    const header = wrap.querySelector('[data-final-header]')
    const rows = wrap.querySelectorAll('[data-podium-row]')
    const scores = wrap.querySelectorAll('[data-podium-score]')
    const anims = []

    const tl = createTimeline({
      defaults: { ease: EASE.out },
      onComplete: utils.cleanInlineStyles,
    })
    if (header) {
      tl.add(header, { opacity: [0, 1], translateY: [12, 0], duration: DURATION.normal }, 0)
    }
    if (rows.length) {
      tl.add(
        rows,
        {
          opacity: [0, 1],
          translateY: [18, 0],
          scale: [0.95, 1],
          delay: stagger(110, { from: 'last' }),
          ease: EASE.springSoft(),
        },
        120
      )
    }
    anims.push(tl)

    scores.forEach((el, idx) => {
      const raw = el.getAttribute('data-podium-score')
      const a = animateCountUp(el, raw, { duration: 760, delay: 220 + idx * 80 })
      if (a) anims.push(a)
    })

    let cleanBurst = null
    if (miPuesto >= 1 && miPuesto <= 3) {
      const burstTimer = setTimeout(() => {
        cleanBurst = celebrateBurst(wrap, { count: 40, spreadX: 220, spreadY: 150, duration: 1200 })
      }, 360)
      return () => {
        clearTimeout(burstTimer)
        cleanBurst?.()
        anims.forEach((a) => {
          try {
            a.revert ? a.revert() : a.cancel()
          } catch {
            // ignore
          }
        })
      }
    }

    return () => {
      anims.forEach((a) => {
        try {
          a.revert ? a.revert() : a.cancel()
        } catch {
          // ignore
        }
      })
    }
  }, [miPuesto, podio.length])

  return (
    <div ref={wrapRef} className="flex flex-col items-center gap-6 w-full max-w-md">
      <div data-final-header="" className="text-center">
        <p className="text-xs font-medium text-clay-600 uppercase tracking-wide mb-2">Resultados</p>
        <h2 className="font-display text-3xl font-medium">Fin de la partida</h2>
        {miPuesto > 0 && <p className="text-ink-muted text-sm mt-2">Quedaste en el puesto {miPuesto}.</p>}
      </div>
      <ol className="flex flex-col w-full bg-surface border border-line rounded-lg divide-y divide-line">
        {podio.map((jugador, i) => (
          <li key={jugador.apodo} data-podium-row="" className="flex items-center gap-4 px-5 py-4">
            <span className={`font-display text-4xl font-medium tnum w-10 ${i === 0 ? 'text-clay-600' : 'text-ink-faint'}`}>
              {i + 1}
            </span>
            <span className={`flex-1 truncate text-lg ${jugador.apodo === apodo ? 'font-semibold text-moss-700' : ''}`}>
              {jugador.apodo}
            </span>
            <span data-podium-score={`${jugador.puntaje} pts`} className="font-display text-xl tnum">
              {jugador.puntaje} pts
            </span>
          </li>
        ))}
      </ol>
      {ordenado.length > 3 && <Ranking ranking={ordenado.slice(3)} apodo={apodo} inicio={3} />}
      {identificado ? (
        <div className="flex flex-col items-center gap-3 text-center w-full">
          <Notice tone="success" icon={CheckCircle2}>
            Tu resultado se guardó en tu progreso.
          </Notice>
          <div className="flex flex-wrap justify-center gap-2.5">
            <Button onClick={() => window.location.assign('/?tab=progreso')}>Ver mi progreso</Button>
            <Button variant="secondary" onClick={() => setMostrarPin((v) => !v)}>
              Probar otro PIN
            </Button>
          </div>
        </div>
      ) : (
        <div className="flex flex-col items-center gap-3 text-center w-full">
          <p className="text-sm text-ink-muted">Jugaste como invitado: tu resultado no se guardó.</p>
          <div className="flex flex-wrap justify-center gap-2.5">
            <Button onClick={() => window.location.assign('/')}>
              <UserPlus size={15} />
              Crear cuenta
            </Button>
            <Button variant="secondary" onClick={() => setMostrarPin((v) => !v)}>
              Probar otro PIN
            </Button>
            <Button variant="ghost" onClick={() => window.location.assign('/')}>
              Volver al inicio
            </Button>
          </div>
        </div>
      )}
      {mostrarPin && (
        <div className="w-full">
          <PinJoin size="md" />
        </div>
      )}
    </div>
  )
}

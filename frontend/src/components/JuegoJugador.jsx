import { useCallback, useEffect, useRef, useState } from 'react'
import { CheckCircle2, XCircle, WifiOff } from 'lucide-react'
import { API_BASE, WS_BASE, obtenerJugadorToken, guardarJugadorToken } from '../api.js'
import { useCuentaRegresiva, OPCIONES_JUEGO, LETRAS_OPCION } from '../hooks.js'
import AuthCard from './AuthCard.jsx'
import Spinner from './Spinner.jsx'
import { Button, Field, Input, Notice } from './ui'

const BACKOFF_MS = [1000, 2000, 4000, 8000, 10000]
const MAX_REINTENTOS = 8

export default function JuegoJugador({ pin, sesion, onSesion }) {
  // cargando | no_existe | terminada | formulario | conectando | jugando
  const [fase, setFase] = useState('cargando')
  const [info, setInfo] = useState(null) // { titulo, permitir_invitados }
  const [apodo, setApodo] = useState('')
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
  const datosRef = useRef({ apodo: '', token: null })

  const esEstudiante = sesion?.role === 'estudiante'

  // Con sesión de estudiante, el apodo se prellena con la primera palabra del nombre.
  useEffect(() => {
    if (esEstudiante && sesion.nombre) {
      setApodo((actual) => actual || sesion.nombre.trim().split(/\s+/)[0].slice(0, 20))
    }
  }, [esEstudiante, sesion?.nombre])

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
        if (!data.existe) setFase('no_existe')
        else if (data.estado === 'terminado') setFase('terminada')
        else setFase('formulario')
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
  }, [pin])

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
        case 'bienvenida':
          guardarJugadorToken(pin, msg.jugador_token)
          intentosRef.current = 0
          setReconectando(false)
          setFase('jugando')
          break
        case 'estado':
          setEstado(msg.estado)
          setRanking(msg.ranking || [])
          if (msg.estado === 'terminado') setTerminada(true)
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
          } else if (msg.correcta_index !== undefined) {
            setCierre({ correcta_index: msg.correcta_index, pregunta_index: msg.pregunta_index })
            setDeadline(null)
          }
          break
        case 'error':
          setErrorForm(msg.mensaje || 'Ocurrió un error.')
          cerradoRef.current = true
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

  function unirse(comoInvitado) {
    const apodoLimpio = apodo.trim()
    if (!apodoLimpio) {
      setErrorForm('Elige un apodo para entrar.')
      return
    }
    setErrorForm('')
    const token = !comoInvitado && esEstudiante ? sesion.token : null
    setIdentificado(!!token)
    datosRef.current = { apodo: apodoLimpio, token }
    cerradoRef.current = false
    intentosRef.current = 0
    setFase('conectando')
    conectar()
  }

  function responder(opcionIndex) {
    const ws = wsRef.current
    if (respondio || cierre || !ws || ws.readyState !== WebSocket.OPEN) return
    ws.send(JSON.stringify({ tipo: 'responder', opcion_index: opcionIndex }))
    setRespondio(true)
    setMiOpcion(opcionIndex)
  }

  return (
    <div className="min-h-screen bg-paper text-ink flex flex-col">
      <header className="px-5 md:px-8 py-4 flex items-center justify-between border-b border-line bg-surface">
        <div>
          <p className="font-display text-lg font-medium tracking-tight leading-tight">Agente Educativo</p>
          <p className="text-xs text-ink-muted">Prototipo de tesis · ULEAM</p>
        </div>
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
          <Mensaje titulo="Esa partida no existe" texto="Revisa el PIN o pídele el enlace de nuevo a tu docente." />
        )}

        {fase === 'terminada' && (
          <Mensaje titulo="Esta partida ya terminó" texto="Pide a tu docente que arme una nueva." />
        )}

        {(fase === 'formulario' || fase === 'conectando') && (
          <div className="w-full max-w-sm flex flex-col gap-5">
            <div className="text-center">
              <p className="text-xs font-medium text-clay-600 uppercase tracking-wide mb-1.5">Partida en vivo</p>
              <h1 className="font-display text-2xl font-medium tracking-tight">{info?.titulo || 'Entra a la partida'}</h1>
              {info?.curso_nombre && (
                <p className="text-sm text-ink-muted mt-1.5">
                  Curso: <span className="font-medium text-ink">{info.curso_nombre}</span>
                  {!esEstudiante && ' · solo para estudiantes matriculados'}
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
                    {errorForm}
                    {/matriculado/i.test(errorForm) && (
                      <span className="block mt-1">
                        Únete al curso con su código desde{' '}
                        <a href="/?tab=cursos" className="underline font-medium">
                          Mis cursos
                        </a>
                        .
                      </span>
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
                    Tu sesión es de {sesion.role === 'admin' ? 'administrador' : 'docente'}, y esa cuenta no puede jugar. Usa una
                    cuenta de estudiante
                    {info?.permitir_invitados ? ' o entra como invitado' : ''}.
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
                      {fase === 'conectando' ? 'Entrando...' : 'Entrar como invitado (no se guarda tu resultado)'}
                    </Button>
                  </form>
                )}
                {!info?.permitir_invitados && errorForm && <Notice tone="danger">{errorForm}</Notice>}
              </>
            )}
          </div>
        )}

        {fase === 'jugando' && (
          <Partida
            apodo={datosRef.current.apodo}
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
        )}
      </main>
    </div>
  )
}

function Mensaje({ titulo, texto }) {
  return (
    <div className="text-center max-w-sm">
      <h1 className="font-display text-2xl font-medium mb-2">{titulo}</h1>
      <p className="text-sm text-ink-muted">{texto}</p>
    </div>
  )
}

function Partida({ apodo, estado, pregunta, deadline, respondio, miOpcion, cierre, ranking, terminada, identificado, errorMsg, onResponder }) {
  const segundos = useCuentaRegresiva(deadline)

  if (terminada || estado === 'terminado') {
    return <ResultadoFinal ranking={ranking} apodo={apodo} identificado={identificado} />
  }

  if (!pregunta) {
    const esperando = estado === 'esperando'
    return (
      <div className="flex flex-col items-center gap-4 text-center w-full max-w-md">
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

  const cerrada = !!cierre
  const acerto = cerrada && miOpcion !== null && miOpcion === cierre.correcta_index
  const limite = pregunta.tiempo_limite
  const mostrarCuenta = !cerrada && segundos !== null

  return (
    <div className="flex flex-col gap-6 w-full max-w-3xl">
      <div className="flex flex-col gap-2">
        <div className="flex items-baseline justify-between text-sm text-ink-muted">
          <span className="tnum">
            Pregunta {pregunta.index + 1} de {pregunta.total}
          </span>
          {mostrarCuenta && <span className="font-display text-2xl text-clay-600 tnum leading-none">{segundos}s</span>}
        </div>
        {mostrarCuenta && limite > 0 && (
          <div className="h-0.5 w-full bg-line rounded-full overflow-hidden">
            <div
              className="h-full bg-clay-500 transition-[width] duration-300 ease-linear"
              style={{ width: `${Math.min(100, (segundos / limite) * 100)}%` }}
            />
          </div>
        )}
      </div>

      <h2 className="font-display text-2xl md:text-4xl font-medium text-center leading-snug">{pregunta.pregunta}</h2>

      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
        {pregunta.opciones.map((opcion, i) => {
          const esCorrecta = cerrada && i === cierre.correcta_index
          const esMia = miOpcion === i
          const o = OPCIONES_JUEGO[i % 4]
          const Icon = o.Icon
          let estilo = `${o.bg} ${o.text} ${o.hover}`
          if (cerrada && !esCorrecta) estilo = 'bg-line text-ink-muted'
          else if (!cerrada && respondio && !esMia) estilo = `${o.bg} ${o.text} opacity-40`
          return (
            <button
              key={i}
              onClick={() => onResponder(i)}
              disabled={respondio || cerrada}
              className={`${estilo} rounded-lg px-5 py-5 text-lg font-semibold text-left flex items-center gap-3.5 transition-colors disabled:cursor-default focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-moss-300 focus-visible:ring-offset-2 focus-visible:ring-offset-paper ${
                esCorrecta ? 'ring-2 ring-ink ring-offset-2 ring-offset-paper' : ''
              } ${esMia && !cerrada ? 'ring-2 ring-ink ring-offset-2 ring-offset-paper' : ''}`}
            >
              <Icon size={20} className="shrink-0" fill="currentColor" aria-hidden="true" />
              <span className="flex-1">
                <span className="sr-only">{LETRAS_OPCION[i] || i + 1}: </span>
                {opcion}
              </span>
              {esCorrecta && <CheckCircle2 size={22} className="shrink-0" />}
              {cerrada && esMia && !esCorrecta && <XCircle size={22} className="shrink-0" />}
            </button>
          )
        })}
      </div>

      {!cerrada && respondio && (
        <p className="text-center text-sm text-ink-muted">Respuesta enviada. Esperando al resto...</p>
      )}

      {cerrada && (
        <div className="flex flex-col gap-5 items-center">
          <p className={`font-display text-2xl font-medium ${acerto ? 'text-moss-600' : 'text-ink'}`}>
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
  const ordenado = [...ranking].sort((a, b) => b.puntaje - a.puntaje)
  return (
    <div className="bg-surface border border-line rounded-lg w-full max-w-md p-5 text-left">
      <h3 className="text-xs font-medium text-ink-muted uppercase tracking-wide mb-2">Ranking</h3>
      <ol className="divide-y divide-line text-sm">
        {ordenado.map((jugador, i) => (
          <li
            key={jugador.apodo}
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
  const ordenado = [...ranking].sort((a, b) => b.puntaje - a.puntaje)
  const podio = ordenado.slice(0, 3)
  const miPuesto = ordenado.findIndex((j) => j.apodo === apodo) + 1
  return (
    <div className="flex flex-col items-center gap-6 w-full max-w-md">
      <div className="text-center">
        <p className="text-xs font-medium text-clay-600 uppercase tracking-wide mb-2">Resultados</p>
        <h2 className="font-display text-3xl font-medium">Fin de la partida</h2>
        {miPuesto > 0 && <p className="text-ink-muted text-sm mt-2">Quedaste en el puesto {miPuesto}.</p>}
      </div>
      <ol className="flex flex-col w-full bg-surface border border-line rounded-lg divide-y divide-line">
        {podio.map((jugador, i) => (
          <li key={jugador.apodo} className="flex items-center gap-4 px-5 py-4">
            <span className={`font-display text-4xl font-medium tnum w-10 ${i === 0 ? 'text-clay-600' : 'text-ink-faint'}`}>
              {i + 1}
            </span>
            <span className={`flex-1 truncate text-lg ${jugador.apodo === apodo ? 'font-semibold' : ''}`}>{jugador.apodo}</span>
            <span className="font-display text-xl tnum">{jugador.puntaje} pts</span>
          </li>
        ))}
      </ol>
      {ordenado.length > 3 && <Ranking ranking={ordenado.slice(3)} apodo={apodo} inicio={3} />}
      {identificado ? (
        <div className="flex flex-col items-center gap-3 text-center">
          <Notice tone="success" icon={CheckCircle2}>
            Tu resultado se guardó en tu progreso.
          </Notice>
          <Button onClick={() => window.location.assign('/?tab=progreso')}>Ver mi progreso</Button>
        </div>
      ) : (
        <p className="text-sm text-ink-muted text-center">Jugaste como invitado: tu resultado no se guardó.</p>
      )}
    </div>
  )
}

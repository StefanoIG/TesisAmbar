import { useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react'
import {
  Cpu,
  Maximize2,
  Minimize2,
  RotateCcw,
  Send,
  Sparkles,
  X,
} from 'lucide-react'
import { API_BASE, fetchConSesion, mensajeDeError, pedirJson } from '../api.js'
import {
  animate,
  DURATION,
  EASE,
  prefersReducedMotion,
  stagger,
  TypingDots,
  useEntrance,
  usePresence,
  useStagger,
  utils,
} from '../motion.js'
import { etiquetaCurso } from './CursoSelect.jsx'
import { Button, Chip } from './ui'

const SUBTITULO_ROL = {
  admin: 'Copiloto administrativo',
  docente: 'Copiloto docente',
  estudiante: 'Tutor estudiantil',
}

function sugerenciasPara(rol, seccionActual) {
  const seccion = (seccionActual || '').toLowerCase()

  if (rol === 'estudiante') {
    const baseTutor = [
      '¿Cómo voy y qué debo estudiar?',
      'Analiza mis errores',
      'Explícame JOIN en SQL',
    ]
    if (seccion === 'progreso') {
      return ['¿Qué veo en Mi progreso?', ...baseTutor]
    }
    if (seccion === 'unirse') {
      return ['¿Cómo me uno a un juego?', ...baseTutor]
    }
    if (seccion === 'cursos' || seccion === 'mis_cursos') {
      return ['¿Cómo me inscribo a un curso?', ...baseTutor]
    }
    if (seccion === 'estudiante') {
      return ['¿Para qué sirve registrar un intento?', ...baseTutor]
    }
    return [...baseTutor, 'Ponme un ejercicio práctico']
  }

  switch (seccion) {
    case 'cuestionarios':
      return [
        '¿Qué puedo hacer en Cuestionarios?',
        'Genera 3 preguntas sobre SQL',
        '¿Cómo creo un cuestionario paso a paso?',
        rol === 'admin' ? 'Resumen de la plataforma' : 'Resumen de mis cursos',
      ]
    case 'cursos':
      return [
        '¿Qué puedo hacer en Cursos?',
        '¿Cómo funcionan los períodos?',
        '¿Cómo cargo estudiantes desde Excel?',
        rol === 'admin' ? 'Alertas globales' : '¿Quién está en riesgo?',
      ]
    case 'juego':
      return [
        '¿Cómo lanzo un juego en vivo?',
        '¿Cómo se unen los estudiantes?',
        'Genera 3 preguntas para un quiz',
        '¿Para qué sirve el historial?',
      ]
    case 'historial':
      return [
        '¿Qué muestra el historial de juegos?',
        'Resumen de partidas recientes',
        '¿Qué temas debo reforzar?',
        rol === 'admin' ? 'Alertas globales' : 'Grupos de refuerzo',
      ]
    case 'carga':
      return [
        '¿Cómo importo notas desde Excel?',
        '¿Qué columnas necesita la plantilla?',
        rol === 'admin' ? 'Alertas globales' : '¿Quién está en riesgo?',
      ]
    case 'integraciones':
      return [
        '¿Cómo funcionan las integraciones?',
        '¿Cómo genero un token de webhook?',
        'Resumen de la plataforma',
      ]
    case 'admin':
      return [
        '¿Qué incluye Administración?',
        'Estado del motor IA y el prompt',
        'Alertas académicas globales',
        'Resumen de cursos y períodos',
      ]
    case 'panel':
    case 'docente':
    default:
      if (rol === 'admin') {
        return [
          'Resumen de la plataforma',
          'Alertas académicas globales',
          '¿Qué hay en Administración?',
          '¿Para qué sirve Cuestionarios?',
        ]
      }
      return [
        'Resumen de mis cursos',
        '¿Quién está en riesgo y qué hago?',
        'Grupos de refuerzo sugeridos',
        '¿Cómo lanzo un juego en vivo?',
      ]
  }
}

function seguimientoPara(rol, seccionActual, seccionTitulo) {
  const seccion = (seccionActual || '').toLowerCase()
  const titulo = (seccionTitulo || seccionActual || 'esta sección').trim()
  const sobrePantalla = {
    label: `Sobre ${titulo}`,
    prompt: `¿Qué puedo hacer en ${titulo}?`,
  }
  const pasoAPaso = {
    label: 'Paso a paso',
    prompt: 'Paso a paso',
  }

  if (rol === 'admin') {
    const extra =
      seccion === 'admin'
        ? { label: 'Resumen de cursos', prompt: 'Resumen de cursos y períodos' }
        : { label: 'Motor IA', prompt: 'Estado del motor IA y el prompt' }
    return [
      sobrePantalla,
      pasoAPaso,
      { label: 'Alertas globales', prompt: 'Alertas académicas globales' },
      extra,
    ]
  }

  if (rol === 'docente') {
    const extra =
      seccion === 'cuestionarios' || seccion === 'juego'
        ? { label: '3 preguntas', prompt: 'Genera 3 preguntas sobre SQL' }
        : { label: 'En riesgo', prompt: '¿Quién está en riesgo y qué hago?' }
    return [
      sobrePantalla,
      pasoAPaso,
      extra,
      { label: 'Grupos de refuerzo', prompt: 'Grupos de refuerzo sugeridos' },
    ]
  }

  return [
    sobrePantalla,
    pasoAPaso,
    { label: 'Dame un ejemplo', prompt: 'Dame un ejemplo' },
    { label: 'Ponme un ejercicio', prompt: 'Ponme un ejercicio' },
  ]
}

function saludoInicial(sesion, seccionTitulo) {
  const rol = sesion?.role || 'estudiante'
  const nombre = sesion?.nombre ? sesion.nombre.trim().split(' ')[0] : ''
  const saludo = nombre ? `Hola, ${nombre}.` : 'Hola.'
  const pantalla = seccionTitulo || 'esta sección'

  if (rol === 'admin') {
    return {
      tipo: 'bot',
      esSaludo: true,
      texto: `${saludo} Soy tu copiloto administrativo (Viendo: ${pantalla}). Pregúntame sobre esta pantalla, cualquier otra sección de la plataforma, alertas globales o el motor IA.`,
      fuente: null,
      promptPersonalizado: false,
    }
  }
  if (rol === 'docente') {
    return {
      tipo: 'bot',
      esSaludo: true,
      texto: `${saludo} Soy tu copiloto docente (Viendo: ${pantalla}). Pregúntame sobre esta pantalla, cualquier otra sección de la plataforma, tus cursos, estudiantes en riesgo o preguntas de práctica.`,
      fuente: null,
      promptPersonalizado: false,
    }
  }
  return {
    tipo: 'bot',
    esSaludo: true,
    texto: `${saludo} Soy tu tutor estudiantil (Viendo: ${pantalla}). Pregúntame sobre esta pantalla o cualquier otra sección de la plataforma, cómo vas o pídeme ejercicios paso a paso.`,
    fuente: null,
    promptPersonalizado: false,
  }
}

export default function AsistenteDrawer({
  sesion,
  seccionActual,
  seccionTitulo,
  abierto,
  onToggle,
  onCerrar,
  onSesionExpirada,
  configVersion = 0,
  onExpandidoChange,
}) {
  const rol = sesion?.role || 'estudiante'
  const [mensajes, setMensajes] = useState(() => [saludoInicial(sesion, seccionTitulo)])
  const [input, setInput] = useState('')
  const [cargando, setCargando] = useState(false)
  const [limpiando, setLimpiando] = useState(false)
  const [confirmarLimpiar, setConfirmarLimpiar] = useState(false)
  const [errorLimpiar, setErrorLimpiar] = useState('')
  const [expandido, setExpandido] = useState(false)
  const [estadoIa, setEstadoIa] = useState(null)
  const [cursos, setCursos] = useState([])
  const [cursoId, setCursoId] = useState('')

  const chatBoxRef = useRef(null)
  const textareaRef = useRef(null)
  const drawerRef = useRef(null)
  const scrimRef = useRef(null)
  const pillRef = useRef(null)
  const pillDotRef = useRef(null)
  const initChipsRef = useRef(null)
  const followChipsRef = useRef(null)
  const confirmRef = useRef(null)
  const prevCountRef = useRef(mensajes.length)

  const { mounted } = usePresence(abierto, DURATION.fast)

  const sugerenciasIniciales = sugerenciasPara(rol, seccionActual)
  const sugerenciasSeguimiento = seguimientoPara(rol, seccionActual, seccionTitulo)
  const tieneConversacion = mensajes.length > 1
  const modoIaActivo = estadoIa?.modo_actual === 'ia'
  const promptPersonalizadoActivo = Boolean(estadoIa?.ai_system_prompt_custom_activo)

  // Mantener el saludo inicial sincronizado con la pantalla actual antes de iniciar conversación.
  useEffect(() => {
    setMensajes((prev) =>
      prev.length === 1 && prev[0]?.esSaludo ? [saludoInicial(sesion, seccionTitulo)] : prev
    )
  }, [sesion, seccionTitulo])

  const cargarEstadoIa = useCallback(async () => {
    try {
      const response = await fetch(`${API_BASE}/sistema/ia`)
      if (response.ok) {
        const data = await response.json()
        setEstadoIa(data)
      }
    } catch {
      // Estado informativo: si falla no bloquea el asistente.
    }
  }, [])

  // Cargar estado de IA al montar, al abrir el panel y cuando el admin guarda cambios de LLM/prompt.
  useEffect(() => {
    cargarEstadoIa()
  }, [cargarEstadoIa, configVersion])

  useEffect(() => {
    if (abierto) {
      cargarEstadoIa()
    }
  }, [abierto, cargarEstadoIa])

  // Para docentes, cargar cursos activos para enfocar el copiloto por curso.
  useEffect(() => {
    if (rol !== 'docente' || !abierto) return undefined
    let cancelado = false
    pedirJson('/docente/cursos?incluir_archivados=false', sesion, onSesionExpirada, 'No se pudieron cargar los cursos.')
      .then((data) => {
        if (cancelado || !Array.isArray(data)) return
        setCursos(data)
        setCursoId((actual) => (actual && !data.some((c) => String(c.id) === actual) ? '' : actual))
      })
      .catch(() => {
        if (!cancelado) setCursos([])
      })
    return () => {
      cancelado = true
    }
  }, [rol, abierto, sesion, onSesionExpirada])

  // Cerrar con tecla Escape cuando está abierto.
  useEffect(() => {
    if (!abierto) return undefined
    const onKeyDownGlobal = (event) => {
      if (event.key === 'Escape') {
        event.preventDefault()
        onCerrar?.()
      }
    }
    window.addEventListener('keydown', onKeyDownGlobal)
    return () => window.removeEventListener('keydown', onKeyDownGlobal)
  }, [abierto, onCerrar])

  // Auto-scroll suave al último mensaje.
  useEffect(() => {
    if (!abierto || !chatBoxRef.current) return
    const contenedor = chatBoxRef.current
    if (typeof contenedor.scrollTo === 'function') {
      contenedor.scrollTo({ top: contenedor.scrollHeight, behavior: 'smooth' })
    } else {
      contenedor.scrollTop = contenedor.scrollHeight
    }
  }, [mensajes, cargando, abierto])

  // Enfocar el campo de entrada al abrir el panel.
  useEffect(() => {
    if (!abierto || cargando) return undefined
    const timer = setTimeout(() => {
      textareaRef.current?.focus()
    }, 60)
    return () => clearTimeout(timer)
  }, [abierto, cargando])

  // Slide-in/out drawer + mobile scrim fade via usePresence.
  useLayoutEffect(() => {
    if (!mounted || prefersReducedMotion()) return undefined
    const drawer = drawerRef.current
    const scrim = scrimRef.current
    const anims = []
    if (drawer) {
      anims.push(
        animate(
          drawer,
          abierto
            ? { translateX: ['100%', '0%'], opacity: [0.85, 1], duration: DURATION.normal, ease: EASE.expo }
            : { translateX: ['0%', '100%'], opacity: [1, 0.85], duration: DURATION.fast, ease: EASE.in }
        )
      )
    }
    if (scrim) {
      anims.push(
        animate(scrim, {
          opacity: abierto ? [0, 1] : [1, 0],
          duration: abierto ? DURATION.normal : DURATION.fast,
          ease: abierto ? EASE.out : EASE.in,
        })
      )
    }
    return () => {
      anims.forEach((a) => {
        try {
          a.cancel()
        } catch {
          // ignore
        }
      })
    }
  }, [abierto, mounted])

  // Floating pill entrance + breathing ochre AI dot when drawer is closed.
  useEntrance(
    pillRef,
    { y: 10, scale: 0.9, duration: DURATION.normal, ease: EASE.springSoft, enabled: !mounted },
    [mounted]
  )

  useLayoutEffect(() => {
    const dot = pillDotRef.current
    if (mounted || !modoIaActivo || !dot || prefersReducedMotion()) return undefined
    const anim = animate(dot, {
      scale: [1, 1.45, 1],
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
  }, [mounted, modoIaActivo])

  // Animate ONLY newly appended messages (existing items never re-animate).
  useLayoutEffect(() => {
    const prev = prevCountRef.current
    prevCountRef.current = mensajes.length
    if (!mounted || mensajes.length <= prev || prefersReducedMotion()) return undefined
    const box = chatBoxRef.current
    if (!box) return undefined
    const allNodes = box.querySelectorAll('[data-chat-msg]')
    const newNodes = Array.from(allNodes).slice(prev)
    if (!newNodes.length) return undefined
    const anim = animate(newNodes, {
      opacity: [0, 1],
      translateY: [10, 0],
      scale: [0.98, 1],
      delay: stagger(35),
      duration: DURATION.fast,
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
  }, [mensajes.length, mounted])

  useStagger(
    initChipsRef,
    'button',
    { y: 6, step: 35, duration: DURATION.fast, ease: EASE.out, enabled: mounted && abierto && !tieneConversacion },
    [mounted, abierto, tieneConversacion, seccionActual]
  )

  useStagger(
    followChipsRef,
    'button',
    { x: 6, y: 0, step: 35, duration: DURATION.fast, ease: EASE.out, enabled: mounted && abierto && tieneConversacion },
    [mounted, abierto, tieneConversacion]
  )

  useEntrance(
    confirmRef,
    { y: 6, duration: DURATION.fast, ease: EASE.out, enabled: confirmarLimpiar },
    [confirmarLimpiar]
  )

  function alternarAncho() {
    const siguiente = !expandido
    setExpandido(siguiente)
    onExpandidoChange?.(siguiente)
  }

  function agregarMensaje(item) {
    setMensajes((prev) => [...prev, item])
  }

  async function enviarMensaje(textoForzado) {
    if (cargando || limpiando) return
    const mensaje = (textoForzado ?? input).trim()
    if (!mensaje) return

    setConfirmarLimpiar(false)
    setErrorLimpiar('')
    agregarMensaje({ tipo: 'user', texto: mensaje })
    setInput('')
    setCargando(true)

    try {
      const payload = {
        mensaje,
        curso_id: rol === 'docente' && cursoId ? Number(cursoId) : null,
        seccion_actual: seccionActual || null,
      }
      const response = await fetchConSesion(
        `${API_BASE}/asistente/mensaje`,
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(payload),
        },
        sesion.token,
        onSesionExpirada
      )
      if (!response.ok) {
        throw new Error(await mensajeDeError(response, 'No se pudo obtener respuesta del asistente.'))
      }
      const data = await response.json()
      agregarMensaje({
        tipo: 'bot',
        texto: data.respuesta,
        fuente: data.fuente || 'reglas',
        promptPersonalizado: Boolean(data.prompt_personalizado),
      })
    } catch (error) {
      agregarMensaje({
        tipo: 'error',
        texto: error.message || 'No se pudo conectar con el asistente.',
      })
    } finally {
      setCargando(false)
    }
  }

  function onSubmit(event) {
    event.preventDefault()
    enviarMensaje()
  }

  function onComposerKeyDown(event) {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault()
      enviarMensaje()
    }
  }

  function solicitarReiniciar() {
    if (!tieneConversacion || cargando || limpiando) return
    setErrorLimpiar('')
    setConfirmarLimpiar(true)
  }

  async function confirmarReiniciar() {
    setLimpiando(true)
    setErrorLimpiar('')
    try {
      const response = await fetchConSesion(
        `${API_BASE}/asistente/historial`,
        { method: 'DELETE' },
        sesion.token,
        onSesionExpirada
      )
      if (!response.ok) {
        throw new Error(await mensajeDeError(response, 'No se pudo reiniciar la conversación.'))
      }
      setMensajes([saludoInicial(sesion, seccionTitulo)])
      setConfirmarLimpiar(false)
    } catch (error) {
      setErrorLimpiar(error.message || 'No se pudo reiniciar la conversación.')
    } finally {
      setLimpiando(false)
    }
  }

  if (!mounted) {
    return (
      <button
        ref={pillRef}
        type="button"
        onClick={onToggle}
        aria-label="Abrir asistente educativo"
        aria-expanded={false}
        className="fixed bottom-5 right-5 z-40 bg-moss-900 hover:bg-moss-800 text-paper shadow-lg border border-moss-700/60 rounded-full px-4 py-2.5 flex items-center gap-2.5 transition-[color,background-color,transform] duration-150 active:scale-[0.97] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-moss-300 focus-visible:ring-offset-2 focus-visible:ring-offset-paper"
      >
        <Sparkles size={16} className="text-ochre shrink-0" aria-hidden="true" />
        <span className="text-sm font-medium">Asistente</span>
        {modoIaActivo && (
          <span
            ref={pillDotRef}
            className="w-2 h-2 rounded-full bg-ochre shrink-0"
            title="IA activa"
            aria-hidden="true"
          />
        )}
      </button>
    )
  }

  return (
    <>
      {/* Scrim sutil solo en móvil/tablet; en escritorio no bloquea el espacio de trabajo */}
      <div
        ref={scrimRef}
        aria-hidden="true"
        onClick={onCerrar}
        className="fixed inset-0 z-30 bg-ink/25 lg:hidden"
      />

      <aside
        ref={drawerRef}
        role="complementary"
        aria-label="Asistente educativo"
        className={`fixed inset-y-0 right-0 z-40 w-full flex flex-col bg-surface border-l border-line shadow-2xl transition-[width] duration-200 ${
          expandido ? 'sm:w-[560px]' : 'sm:w-[420px]'
        }`}
      >
        {/* Cabecera */}
        <header className="bg-moss-900 text-paper px-5 py-4 shrink-0 flex flex-col gap-3">
          <div className="flex items-start justify-between gap-3">
            <div className="flex items-start gap-2.5 min-w-0">
              <span className="w-8 h-8 rounded-lg bg-white/10 border border-white/15 flex items-center justify-center shrink-0 mt-0.5">
                <Sparkles size={16} className="text-ochre" aria-hidden="true" />
              </span>
              <div className="min-w-0">
                <h2 className="font-display text-base font-medium text-paper leading-tight truncate">
                  Asistente educativo
                </h2>
                <p className="text-xs text-paper/75 mt-0.5 truncate">
                  {SUBTITULO_ROL[rol] || 'Asistente'}
                </p>
              </div>
            </div>

            <div className="flex items-center gap-1 shrink-0">
              <button
                type="button"
                onClick={solicitarReiniciar}
                disabled={!tieneConversacion || cargando || limpiando}
                title="Nueva conversación"
                aria-label="Nueva conversación"
                className="p-1.5 rounded-lg text-paper/80 hover:text-paper hover:bg-white/10 disabled:opacity-40 disabled:cursor-not-allowed transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ochre"
              >
                <RotateCcw size={15} />
              </button>
              <button
                type="button"
                onClick={alternarAncho}
                title={expandido ? 'Vista compacta' : 'Ampliar panel'}
                aria-label={expandido ? 'Vista compacta' : 'Ampliar panel'}
                className="hidden sm:inline-flex p-1.5 rounded-lg text-paper/80 hover:text-paper hover:bg-white/10 transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ochre"
              >
                {expandido ? <Minimize2 size={15} /> : <Maximize2 size={15} />}
              </button>
              <button
                type="button"
                onClick={onCerrar}
                title="Cerrar asistente (Esc)"
                aria-label="Cerrar asistente"
                className="p-1.5 rounded-lg text-paper/80 hover:text-paper hover:bg-white/10 transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ochre"
              >
                <X size={16} />
              </button>
            </div>
          </div>

          {estadoIa && (
            <div className="flex flex-wrap items-center gap-1.5">
              <span
                className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-[11px] font-medium border ${
                  modoIaActivo
                    ? 'bg-ochre/20 text-ochre-50 border-ochre/40'
                    : 'bg-white/10 text-paper/85 border-white/15'
                }`}
              >
                {modoIaActivo ? (
                  <span className="w-1.5 h-1.5 rounded-full bg-ochre" aria-hidden="true" />
                ) : (
                  <Cpu size={11} aria-hidden="true" />
                )}
                {modoIaActivo ? 'IA activa' : 'Motor de reglas'}
              </span>

              {promptPersonalizadoActivo && (
                <span className="inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[11px] font-medium bg-white/10 text-paper/90 border border-white/20">
                  Prompt personalizado
                </span>
              )}
            </div>
          )}
        </header>

        {/* Barra de contexto */}
        <div className="bg-paper/70 border-b border-line px-4 py-2.5 shrink-0 flex flex-wrap items-center justify-between gap-2">
          <span className="inline-flex items-center gap-1.5 rounded-md bg-surface border border-line px-2.5 py-1 text-xs text-ink-muted max-w-full">
            <span className="w-1.5 h-1.5 rounded-full bg-moss-500 shrink-0" aria-hidden="true" />
            <span className="truncate">
              Viendo: <strong className="font-medium text-ink">{seccionTitulo || seccionActual || 'Inicio'}</strong>
            </span>
          </span>

          {rol === 'docente' && cursos.length > 0 && (
            <select
              aria-label="Filtrar contexto por curso"
              value={cursoId}
              disabled={cargando}
              onChange={(event) => setCursoId(event.target.value)}
              className="max-w-full sm:max-w-[210px] bg-surface text-ink border border-line-strong rounded-md px-2.5 py-1 text-xs transition-colors hover:border-ink-faint focus:outline-none focus:border-moss-500 focus-visible:ring-2 focus-visible:ring-moss-300 disabled:opacity-60"
            >
              <option value="">Todos mis cursos</option>
              {cursos.map((curso) => (
                <option key={curso.id} value={curso.id}>
                  {etiquetaCurso(curso)}
                </option>
              ))}
            </select>
          )}
        </div>

        {/* Hilo de mensajes */}
        <div ref={chatBoxRef} className="flex-1 overflow-y-auto px-4 py-4 flex flex-col gap-3">
          {mensajes.map((msg, index) => (
            <DrawerMessageBubble key={index} msg={msg} />
          ))}

          {cargando && (
            <div
              role="status"
              aria-live="polite"
              className="self-start bg-paper border border-line rounded-lg px-3.5 py-2.5 inline-flex items-center gap-2.5 text-xs text-ink-muted"
            >
              <TypingDots dotClassName="bg-moss-500" />
              <span>Escribiendo...</span>
            </div>
          )}
        </div>

        {/* Sugerencias iniciales */}
        {!tieneConversacion && (
          <div className="border-t border-line/70 bg-paper/40 px-4 py-3 flex flex-col gap-2 shrink-0">
            <span className="text-[11px] font-medium text-ink-muted">
              Sugerencias para {seccionTitulo || 'esta sección'}
            </span>
            <div ref={initChipsRef} className="flex flex-wrap gap-1.5">
              {sugerenciasIniciales.map((texto) => (
                <Chip
                  key={texto}
                  disabled={cargando}
                  onClick={() => enviarMensaje(texto)}
                  className="text-left"
                >
                  {texto}
                </Chip>
              ))}
            </div>
          </div>
        )}

        {/* Confirmación inline de nueva conversación */}
        {confirmarLimpiar && (
          <div ref={confirmRef} className="border-t border-line bg-ochre-50 px-4 py-2.5 flex flex-col gap-2 text-xs text-ink shrink-0">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span>¿Iniciar una conversación nueva? Se reiniciará la memoria del asistente.</span>
              <span className="flex items-center gap-2">
                <Button size="sm" variant="danger" disabled={limpiando} onClick={confirmarReiniciar}>
                  {limpiando ? 'Reiniciando...' : 'Sí, reiniciar'}
                </Button>
                <Button
                  size="sm"
                  variant="secondary"
                  disabled={limpiando}
                  onClick={() => {
                    setConfirmarLimpiar(false)
                    setErrorLimpiar('')
                  }}
                >
                  Cancelar
                </Button>
              </span>
            </div>
            {errorLimpiar && (
              <p role="alert" className="text-danger-700 bg-danger-50 border border-danger/30 rounded-md px-2.5 py-1.5">
                {errorLimpiar}
              </p>
            )}
          </div>
        )}

        {/* Acciones rápidas de seguimiento */}
        {tieneConversacion && (
          <div ref={followChipsRef} className="border-t border-line bg-paper/50 px-4 py-2 flex items-center gap-1.5 overflow-x-auto shrink-0">
            <span className="text-[11px] font-medium text-ink-muted mr-0.5 shrink-0">Seguir:</span>
            {sugerenciasSeguimiento.map((item) => (
              <Chip
                key={`${item.label}-${item.prompt}`}
                disabled={cargando || limpiando}
                onClick={() => enviarMensaje(item.prompt)}
                className="px-2.5 py-1 text-[11px] whitespace-nowrap shrink-0"
              >
                {item.label}
              </Chip>
            ))}
          </div>
        )}

        {/* Compositor */}
        <form onSubmit={onSubmit} className="border-t border-line bg-paper p-3.5 flex flex-col gap-2 shrink-0">
          <textarea
            ref={textareaRef}
            aria-label="Mensaje para el asistente"
            rows={2}
            maxLength={2000}
            value={input}
            disabled={cargando || limpiando}
            onChange={(event) => setInput(event.target.value)}
            onKeyDown={onComposerKeyDown}
            placeholder={
              rol === 'admin'
                ? 'Pregunta sobre la plataforma, alertas o el motor IA...'
                : rol === 'docente'
                  ? 'Consulta sobre tus cursos, riesgos o pide preguntas...'
                  : 'Escribe tu duda o pide un ejercicio práctico...'
            }
            className="w-full bg-surface text-ink border border-line-strong rounded-lg px-3 py-2 text-sm transition-colors hover:border-ink-faint focus:outline-none focus:border-moss-500 focus-visible:ring-2 focus-visible:ring-moss-300 disabled:opacity-60 disabled:cursor-not-allowed min-h-14 max-h-36 resize-none"
          />
          <div className="flex items-center justify-between gap-2">
            <span className="text-[11px] text-ink-faint">Enter envía · Shift+Enter nueva línea</span>
            <Button type="submit" size="sm" disabled={cargando || limpiando || !input.trim()}>
              <Send size={14} />
              {cargando ? 'Enviando...' : 'Enviar'}
            </Button>
          </div>
        </form>
      </aside>
    </>
  )
}

function DrawerMessageBubble({ msg }) {
  if (msg.tipo === 'user') {
    return (
      <div data-chat-msg="" className="flex flex-col items-end self-end max-w-[88%]">
        <div className="px-3.5 py-2.5 rounded-lg text-sm leading-relaxed break-words whitespace-pre-wrap bg-moss-900 text-paper">
          {msg.texto}
        </div>
      </div>
    )
  }

  if (msg.tipo === 'error') {
    return (
      <div data-chat-msg="" className="flex flex-col items-start self-start max-w-[88%]">
        <div className="px-3.5 py-2.5 rounded-lg text-sm leading-relaxed break-words whitespace-pre-wrap bg-danger-50 border border-danger/30 text-danger-700">
          <X size={13} className="inline mr-1" />
          {msg.texto}
        </div>
      </div>
    )
  }

  return (
    <div data-chat-msg="" className="flex flex-col items-start self-start gap-1 max-w-[90%]">
      <div className="px-3.5 py-2.5 rounded-lg text-sm leading-relaxed break-words whitespace-pre-wrap bg-paper border border-line text-ink">
        {msg.texto}
      </div>
      {msg.fuente && (
        <div className="flex flex-wrap items-center gap-1.5 px-1 text-[11px] text-ink-faint">
          <span>{msg.fuente === 'ia' ? 'Asistido por IA' : 'Guía por reglas'}</span>
          {msg.promptPersonalizado && (
            <span className="rounded px-1.5 py-0.5 text-[10px] font-medium bg-moss-50 text-moss-700 border border-moss-200">
              Prompt personalizado
            </span>
          )}
        </div>
      )}
    </div>
  )
}

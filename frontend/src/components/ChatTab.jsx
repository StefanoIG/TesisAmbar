import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { Cpu, RotateCcw, Send, Sparkles, X } from 'lucide-react'
import { API_BASE, fetchConSesion, mensajeDeError } from '../api.js'
import {
  animate,
  DURATION,
  EASE,
  prefersReducedMotion,
  stagger,
  TypingDots,
  useEntrance,
  useStagger,
  utils,
} from '../motion.js'
import { Badge, Button, Chip, Textarea } from './ui'

const SUGERENCIAS_INICIALES = [
  '¿Cómo voy y qué debo estudiar?',
  'Analiza mis errores',
  'Explícame JOIN en SQL',
  'Ponme un ejercicio práctico',
]

const ACCIONES_SEGUIMIENTO = [
  'Dame un ejemplo',
  'Ponme un ejercicio',
  'Dame una pista',
  'Explícalo más fácil',
]

function saludoInicial(sesion) {
  return {
    tipo: 'bot',
    texto: `Hola${sesion.nombre ? `, ${sesion.nombre.split(' ')[0]}` : ''}. Soy tu tutor educativo. Pregúntame qué tema quieres repasar o qué error no entiendes.`,
    origen: null,
  }
}

export default function ChatTab({ sesion, onSesionExpirada }) {
  const [mensajes, setMensajes] = useState(() => [saludoInicial(sesion)])
  const [input, setInput] = useState('')
  const [cargando, setCargando] = useState(false)
  const [confirmarLimpiar, setConfirmarLimpiar] = useState(false)
  const [modoIa, setModoIa] = useState(null) // 'ia' | 'reglas' | null
  const chatBoxRef = useRef(null)
  const initChipsRef = useRef(null)
  const followChipsRef = useRef(null)
  const confirmRef = useRef(null)
  const prevCountRef = useRef(mensajes.length)

  const tieneMensajesUsuario = mensajes.some((m) => m.tipo === 'user')

  // Animate only newly appended chat bubbles.
  useLayoutEffect(() => {
    const prev = prevCountRef.current
    prevCountRef.current = mensajes.length
    if (mensajes.length <= prev || prefersReducedMotion()) return undefined
    const box = chatBoxRef.current
    if (!box) return undefined
    const nodes = Array.from(box.querySelectorAll('[data-chat-msg]')).slice(prev)
    if (!nodes.length) return undefined
    const anim = animate(nodes, {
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
  }, [mensajes.length])

  useStagger(
    initChipsRef,
    'button',
    { y: 6, step: 40, duration: DURATION.fast, ease: EASE.out, enabled: !tieneMensajesUsuario },
    [tieneMensajesUsuario]
  )

  useStagger(
    followChipsRef,
    'button',
    { x: 6, y: 0, step: 35, duration: DURATION.fast, ease: EASE.out, enabled: mensajes.length > 1 },
    [mensajes.length > 1]
  )

  useEntrance(confirmRef, { y: 6, duration: DURATION.fast, ease: EASE.out, enabled: confirmarLimpiar }, [confirmarLimpiar])

  useEffect(() => {
    let cancelado = false
    fetch(`${API_BASE}/sistema/ia`)
      .then((res) => (res.ok ? res.json() : null))
      .then((data) => {
        if (!cancelado && data?.modo_actual) setModoIa(data.modo_actual)
      })
      .catch(() => {})
    return () => {
      cancelado = true
    }
  }, [])

  useEffect(() => {
    if (chatBoxRef.current) {
      chatBoxRef.current.scrollTop = chatBoxRef.current.scrollHeight
    }
  }, [mensajes, cargando])

  function agregarMensaje(texto, tipo, origen = null) {
    setMensajes((prev) => [...prev, { tipo, texto, origen }])
  }

  async function enviarChat(mensajeForzado) {
    if (cargando) return
    const mensaje = (mensajeForzado ?? input).trim()
    if (!mensaje) return

    setConfirmarLimpiar(false)
    agregarMensaje(mensaje, 'user')
    setInput('')
    setCargando(true)

    try {
      const response = await fetchConSesion(
        `${API_BASE}/chatbot/mensaje`,
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ mensaje }),
        },
        sesion.token,
        onSesionExpirada
      )

      if (!response.ok) throw new Error(await mensajeDeError(response, 'No se pudo enviar el mensaje.'))

      const data = await response.json()
      const etiquetaFuente = data.fuente === 'ia' ? 'Asistido por IA' : 'Guía rápida'
      agregarMensaje(data.respuesta, 'bot', etiquetaFuente)
    } catch (error) {
      agregarMensaje(error.message || 'No se pudo obtener respuesta.', 'feedback-error')
    } finally {
      setCargando(false)
    }
  }

  function onSubmit(event) {
    event.preventDefault()
    enviarChat()
  }

  function onKeyDown(event) {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault()
      enviarChat()
    }
  }

  function solicitarLimpiar() {
    if (!tieneMensajesUsuario) return
    setConfirmarLimpiar(true)
  }

  function confirmarLimpiarChat() {
    setMensajes([saludoInicial(sesion)])
    setConfirmarLimpiar(false)
    fetchConSesion(
      `${API_BASE}/asistente/historial`,
      { method: 'DELETE' },
      sesion.token,
      onSesionExpirada
    ).catch(() => {})
  }

  return (
    <div className="bg-surface rounded-lg border border-line flex flex-col overflow-hidden h-[calc(100vh-14rem)] min-h-[460px] max-h-[680px]">
      <div className="flex items-center justify-between gap-3 px-5 py-3 border-b border-line bg-paper/60">
        <div className="flex items-center gap-2.5 min-w-0">
          <span className="text-sm font-medium text-ink">Tutor educativo</span>
          {modoIa && (
            <Badge tone={modoIa === 'ia' ? 'moss' : 'neutral'}>
              {modoIa === 'ia' ? <Sparkles size={12} aria-hidden="true" /> : <Cpu size={12} aria-hidden="true" />}
              {modoIa === 'ia' ? 'Asistido por IA' : 'Guía rápida'}
            </Badge>
          )}
        </div>
        {tieneMensajesUsuario && (
          <Button variant="ghost" size="sm" onClick={solicitarLimpiar} disabled={cargando}>
            <RotateCcw size={13} />
            Nueva conversación
          </Button>
        )}
      </div>

      <div ref={chatBoxRef} className="flex-1 overflow-y-auto px-5 py-5 flex flex-col gap-3">
        {mensajes.map((mensaje, index) => (
          <MessageBubble key={index} tipo={mensaje.tipo} texto={mensaje.texto} origen={mensaje.origen} />
        ))}
        {cargando && (
          <div
            role="status"
            aria-live="polite"
            className="self-start bg-paper border border-line rounded-lg px-4 py-2.5 inline-flex items-center gap-2.5 text-xs text-ink-muted"
          >
            <TypingDots dotClassName="bg-moss-500" />
            <span>Escribiendo...</span>
          </div>
        )}
      </div>

      {!tieneMensajesUsuario && (
        <div ref={initChipsRef} className="flex flex-wrap gap-2 px-5 pb-3">
          {SUGERENCIAS_INICIALES.map((texto) => (
            <Chip key={texto} disabled={cargando} onClick={() => enviarChat(texto)}>
              {texto}
            </Chip>
          ))}
        </div>
      )}

      {confirmarLimpiar && (
        <div ref={confirmRef} className="border-t border-line bg-ochre-50 px-4 py-2.5 flex flex-wrap items-center justify-between gap-2 text-xs text-ink">
          <span>¿Iniciar una conversación nueva? Se limpiará el historial visible.</span>
          <span className="flex items-center gap-2">
            <Button size="sm" variant="danger" onClick={confirmarLimpiarChat}>
              Sí, reiniciar
            </Button>
            <Button size="sm" variant="secondary" onClick={() => setConfirmarLimpiar(false)}>
              Cancelar
            </Button>
          </span>
        </div>
      )}

      {mensajes.length > 1 && (
        <div ref={followChipsRef} className="border-t border-line bg-paper/50 px-4 py-2 flex flex-wrap items-center gap-1.5">
          <span className="text-[11px] font-medium text-ink-muted mr-1">Seguir:</span>
          {ACCIONES_SEGUIMIENTO.map((texto) => (
            <Chip key={texto} disabled={cargando} onClick={() => enviarChat(texto)} className="px-2.5 py-1 text-[11px]">
              {texto}
            </Chip>
          ))}
        </div>
      )}

      <form onSubmit={onSubmit} className="border-t border-line bg-paper p-4 flex flex-col gap-2.5">
        <Textarea
          aria-label="Mensaje"
          value={input}
          disabled={cargando}
          onChange={(event) => setInput(event.target.value)}
          onKeyDown={onKeyDown}
          placeholder="Escribe una pregunta o cuéntame qué tema quieres repasar..."
          className="min-h-16"
        />
        <div className="flex items-center justify-between gap-3">
          <span className="text-xs text-ink-faint">Enter para enviar · Shift+Enter para salto de línea</span>
          <Button type="submit" disabled={cargando || !input.trim()}>
            <Send size={15} />
            {cargando ? 'Enviando...' : 'Enviar'}
          </Button>
        </div>
      </form>
    </div>
  )
}

function MessageBubble({ tipo, texto, origen }) {
  const estilos = {
    user: 'bg-moss-500 text-white self-end',
    bot: 'bg-paper border border-line text-ink self-start',
    'feedback-error': 'bg-danger-50 border border-danger/30 text-danger-700 self-start',
  }

  return (
    <div data-chat-msg="" className={`flex flex-col gap-1 max-w-[85%] ${tipo === 'user' ? 'self-end items-end' : 'self-start items-start'}`}>
      <div className={`px-4 py-2.5 rounded-lg text-sm leading-relaxed break-words whitespace-pre-wrap ${estilos[tipo] || estilos.bot}`}>
        {tipo === 'feedback-error' && <X size={14} className="inline mr-1" />}
        {texto}
      </div>
      {tipo === 'bot' && origen && <span className="text-[11px] text-ink-faint px-1">{origen}</span>}
    </div>
  )
}

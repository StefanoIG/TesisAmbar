import { useEffect, useRef, useState } from 'react'
import { Send, Eraser, X } from 'lucide-react'
import { API_BASE, fetchConSesion, mensajeDeError } from '../api.js'
import Spinner from './Spinner.jsx'
import { Button, Chip, Textarea } from './ui'

const SUGERENCIAS = [
  'No entiendo las ecuaciones',
  'Ayúdame con comprensión lectora',
  'Explícame la célula',
  'Qué debo repasar hoy',
  'No entiendo JOIN',
]

export default function ChatTab({ sesion, onSesionExpirada }) {
  const [mensajes, setMensajes] = useState(() => [
    {
      tipo: 'bot',
      texto: `Hola${sesion.nombre ? `, ${sesion.nombre.split(' ')[0]}` : ''}. Soy tu chatbot educativo. Pregúntame qué tema quieres repasar o qué error no entiendes.`,
    },
  ])
  const [input, setInput] = useState('')
  const [cargando, setCargando] = useState(false)
  const chatBoxRef = useRef(null)

  useEffect(() => {
    if (chatBoxRef.current) {
      chatBoxRef.current.scrollTop = chatBoxRef.current.scrollHeight
    }
  }, [mensajes])

  function agregarMensaje(texto, tipo) {
    setMensajes((prev) => [...prev, { tipo, texto }])
  }

  async function enviarChat(mensajeForzado) {
    const mensaje = (mensajeForzado ?? input).trim()
    if (!mensaje) return

    agregarMensaje(`Tú: ${mensaje}`, 'user')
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

      if (!response.ok) throw new Error(await mensajeDeError(response))

      const data = await response.json()
      agregarMensaje(`Agente: ${data.respuesta} (${data.fuente || 'fuente desconocida'})`, 'bot')
    } catch (error) {
      agregarMensaje('Error: ' + error.message, 'feedback-error')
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

  function limpiarChat() {
    setMensajes([])
  }

  return (
    <div className="bg-surface rounded-lg border border-line flex flex-col overflow-hidden h-[640px]">
      <div ref={chatBoxRef} className="flex-1 overflow-y-auto px-5 py-5 flex flex-col gap-3">
        {mensajes.map((mensaje, index) => (
          <MessageBubble key={index} tipo={mensaje.tipo} texto={mensaje.texto} />
        ))}
        {cargando && (
          <div className="self-center py-2">
            <Spinner size="md" />
          </div>
        )}
      </div>

      <div className="flex flex-wrap gap-2 px-5 pb-3">
        {SUGERENCIAS.map((texto) => (
          <Chip key={texto} onClick={() => enviarChat(texto)}>
            {texto}
          </Chip>
        ))}
      </div>

      <form onSubmit={onSubmit} className="border-t border-line bg-paper p-4 flex flex-col gap-3">
        <Textarea
          aria-label="Mensaje"
          value={input}
          onChange={(event) => setInput(event.target.value)}
          onKeyDown={onKeyDown}
          placeholder="Escribe una pregunta o cuéntame qué error quieres repasar... (ej: no entiendo las ecuaciones)"
        />
        <div className="flex gap-2.5">
          <Button type="submit" className="flex-1">
            <Send size={15} />
            Enviar pregunta
          </Button>
          <Button variant="secondary" onClick={limpiarChat} className="flex-1">
            <Eraser size={15} />
            Limpiar chat
          </Button>
        </div>
      </form>
    </div>
  )
}

function MessageBubble({ tipo, texto }) {
  const estilos = {
    user: 'bg-moss-500 text-white self-end',
    bot: 'bg-paper border border-line text-ink self-start',
    'feedback-error': 'bg-danger-50 border border-danger/30 text-danger-700 self-start',
  }

  return (
    <div className={`px-4 py-2.5 rounded-lg max-w-[85%] text-sm leading-relaxed break-words ${estilos[tipo] || estilos.bot}`}>
      {tipo === 'feedback-error' && <X size={14} className="inline mr-1" />}
      {texto}
    </div>
  )
}

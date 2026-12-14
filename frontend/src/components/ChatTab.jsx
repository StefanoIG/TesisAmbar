import { useEffect, useRef, useState } from 'react'
import { Send, Eraser, X } from 'lucide-react'
import { API_BASE, obtenerDeviceKey, guardarDeviceKey } from '../api.js'
import Spinner from './Spinner.jsx'

const SUGERENCIAS = [
  'No entiendo las ecuaciones',
  'Ayúdame con comprensión lectora',
  'Explícame la célula',
  'Qué debo repasar hoy',
  'No entiendo JOIN',
]

export default function ChatTab({ studentId, setStudentId, nombre, setNombre }) {
  const [mensajes, setMensajes] = useState([
    { tipo: 'bot', texto: 'Hola, soy tu chatbot educativo. Pregúntame qué tema quieres repasar o qué error no entiendes.' },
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

    const id = studentId.trim() || 'A01'

    try {
      const response = await fetch(`${API_BASE}/chatbot/mensaje`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          student_id: id,
          nombre: nombre.trim() || null,
          mensaje,
          device_key: obtenerDeviceKey(id),
        }),
      })

      if (!response.ok) {
        if (response.status === 403) {
          const detalle = await response.json().catch(() => null)
          throw new Error(
            detalle?.detail ||
              'Este ID de estudiante ya está en uso desde otro dispositivo o navegador. Si es tuyo, usalo desde donde lo registraste la primera vez. Si no, probá con otro ID.'
          )
        }
        throw new Error(`Error: ${response.status}`)
      }

      const data = await response.json()
      if (data.device_key) {
        guardarDeviceKey(id, data.device_key)
      }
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
    <div className="bg-white rounded-xl shadow-sm border border-stone-200 flex flex-col overflow-hidden h-[600px] max-w-3xl">
      <div className="flex flex-wrap gap-2 px-4 pt-4 pb-1">
        <input
          type="text"
          placeholder="ID estudiante"
          value={studentId}
          onChange={(event) => setStudentId(event.target.value)}
          className="border border-stone-200 rounded-lg px-2.5 py-1.5 text-xs w-28"
        />
        <input
          type="text"
          placeholder="Nombre (opcional)"
          value={nombre}
          onChange={(event) => setNombre(event.target.value)}
          className="border border-stone-200 rounded-lg px-2.5 py-1.5 text-xs w-40"
        />
      </div>

      <div className="flex flex-wrap gap-2 px-4 pt-2">
        {SUGERENCIAS.map((texto) => (
          <button
            key={texto}
            onClick={() => enviarChat(texto)}
            className="border border-stone-200 text-stone-600 rounded-md px-2.5 py-1.5 text-xs hover:border-brand-400 hover:text-brand-700 transition-colors"
          >
            {texto}
          </button>
        ))}
      </div>

      <div ref={chatBoxRef} className="flex-1 overflow-y-auto px-4 py-3 flex flex-col gap-2.5">
        {mensajes.map((mensaje, index) => (
          <MessageBubble key={index} tipo={mensaje.tipo} texto={mensaje.texto} />
        ))}
        {cargando && (
          <div className="self-center py-2">
            <Spinner size="md" />
          </div>
        )}
      </div>

      <form onSubmit={onSubmit} className="border-t border-stone-200 bg-stone-50 p-3.5 flex flex-col gap-2.5">
        <textarea
          value={input}
          onChange={(event) => setInput(event.target.value)}
          onKeyDown={onKeyDown}
          placeholder="Escribe una pregunta o cuéntame qué error quieres repasar... (ej: no entiendo las ecuaciones)"
          className="w-full min-h-20 resize-y border-2 border-stone-200 rounded-lg p-3 text-sm focus:outline-none focus:border-brand-500"
        />
        <div className="flex gap-2.5">
          <button
            type="submit"
            className="flex-1 flex items-center justify-center gap-1.5 bg-brand-700 hover:bg-brand-800 text-white rounded-lg py-2.5 text-sm font-semibold transition-colors"
          >
            <Send size={15} />
            Enviar pregunta
          </button>
          <button
            type="button"
            onClick={limpiarChat}
            className="flex-1 flex items-center justify-center gap-1.5 bg-stone-200 hover:bg-stone-300 text-stone-700 rounded-lg py-2.5 text-sm font-semibold transition-colors"
          >
            <Eraser size={15} />
            Limpiar chat
          </button>
        </div>
      </form>
    </div>
  )
}

function MessageBubble({ tipo, texto }) {
  const estilos = {
    user: 'bg-brand-600 text-white self-end',
    bot: 'bg-stone-100 text-stone-800 self-start',
    'feedback-error': 'bg-red-50 border-l-4 border-red-500 text-stone-800 self-start',
  }

  return (
    <div className={`px-4 py-2.5 rounded-xl max-w-[85%] text-sm break-words ${estilos[tipo] || estilos.bot}`}>
      {tipo === 'feedback-error' && <X size={14} className="inline mr-1 text-red-500" />}
      {texto}
    </div>
  )
}

import { useEffect, useRef, useState } from 'react'
import { Bot, Send, Eraser, X } from 'lucide-react'
import { API_BASE } from '../api.js'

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

    try {
      const response = await fetch(`${API_BASE}/chatbot/mensaje`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          student_id: studentId.trim() || 'A01',
          nombre: nombre.trim() || null,
          mensaje,
        }),
      })

      if (!response.ok) {
        throw new Error(`Error: ${response.status}`)
      }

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
    <div className="bg-white rounded-2xl shadow-sm border border-slate-200 flex flex-col overflow-hidden h-[600px]">
      <div className="bg-brand-700 text-white px-5 py-4 flex items-center justify-center gap-2 font-semibold">
        <Bot size={20} />
        Agente Educativo Inteligente
      </div>

      <div className="flex flex-wrap gap-2 px-4 pt-3 pb-1">
        <input
          type="text"
          placeholder="ID estudiante"
          value={studentId}
          onChange={(event) => setStudentId(event.target.value)}
          className="border border-slate-200 rounded-lg px-2.5 py-1.5 text-xs w-28"
        />
        <input
          type="text"
          placeholder="Nombre (opcional)"
          value={nombre}
          onChange={(event) => setNombre(event.target.value)}
          className="border border-slate-200 rounded-lg px-2.5 py-1.5 text-xs w-40"
        />
      </div>

      <div className="flex flex-wrap gap-2 px-4 pt-2">
        {SUGERENCIAS.map((texto) => (
          <button
            key={texto}
            onClick={() => enviarChat(texto)}
            className="border border-brand-200 bg-brand-50 text-brand-700 rounded-full px-3 py-1.5 text-xs hover:bg-brand-100 transition-colors"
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
            <div className="w-7 h-7 border-[3px] border-slate-200 border-t-brand-500 rounded-full animate-spin" />
          </div>
        )}
      </div>

      <form onSubmit={onSubmit} className="border-t border-slate-200 bg-slate-50 p-3.5 flex flex-col gap-2.5">
        <textarea
          value={input}
          onChange={(event) => setInput(event.target.value)}
          onKeyDown={onKeyDown}
          placeholder="Escribe una pregunta o cuéntame qué error quieres repasar... (ej: no entiendo las ecuaciones)"
          className="w-full min-h-20 resize-y border-2 border-slate-200 rounded-lg p-3 text-sm focus:outline-none focus:border-brand-500"
        />
        <div className="flex gap-2.5">
          <button
            type="submit"
            className="flex-1 flex items-center justify-center gap-1.5 bg-green-600 hover:bg-green-700 text-white rounded-lg py-2.5 text-sm font-semibold transition-colors"
          >
            <Send size={15} />
            Enviar pregunta
          </button>
          <button
            type="button"
            onClick={limpiarChat}
            className="flex-1 flex items-center justify-center gap-1.5 bg-slate-200 hover:bg-slate-300 text-slate-700 rounded-lg py-2.5 text-sm font-semibold transition-colors"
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
    bot: 'bg-slate-100 text-slate-800 self-start',
    'feedback-error': 'bg-red-50 border-l-4 border-red-500 text-slate-800 self-start',
  }

  return (
    <div className={`px-4 py-2.5 rounded-xl max-w-[85%] text-sm break-words ${estilos[tipo] || estilos.bot}`}>
      {tipo === 'feedback-error' && <X size={14} className="inline mr-1 text-red-500" />}
      {texto}
    </div>
  )
}

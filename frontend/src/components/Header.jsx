import { Bot, LogOut } from 'lucide-react'

export default function Header({ sesion, onLogout }) {
  return (
    <header className="bg-white rounded-2xl shadow-sm border border-slate-200 max-w-5xl w-full px-5 py-4 flex items-center justify-between gap-4">
      <div className="flex items-center gap-2">
        <Bot className="text-brand-700" size={22} />
        <span className="font-semibold text-slate-800">Agente Educativo Inteligente</span>
      </div>
      <div className="flex items-center gap-4">
        <p className="text-sm text-slate-600">
          Conectado como <strong className="text-slate-800">{sesion.username}</strong> ({sesion.role})
        </p>
        <button
          onClick={onLogout}
          className="flex items-center gap-1.5 bg-slate-100 hover:bg-slate-200 text-slate-700 rounded-lg px-3 py-2 text-sm font-medium transition-colors"
        >
          <LogOut size={16} />
          Cerrar sesión
        </button>
      </div>
    </header>
  )
}

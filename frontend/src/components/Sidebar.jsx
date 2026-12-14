import { Bot, UserRound, Puzzle, GraduationCap, Settings, LogOut, LogIn } from 'lucide-react'

const ALL_TABS = [
  { id: 'chat', label: 'Chat', icon: Bot },
  { id: 'estudiante', label: 'Estudiante', icon: UserRound },
  { id: 'integraciones', label: 'Integraciones', icon: Puzzle, requiresDocente: true },
  { id: 'docente', label: 'Docente', icon: GraduationCap, requiresDocente: true },
  { id: 'admin', label: 'Admin', icon: Settings, requiresAdmin: true },
]

export default function Sidebar({ activeTab, onChange, role, sesion, onLogout }) {
  const tabs = ALL_TABS.filter((tab) => {
    if (tab.requiresAdmin) return role === 'admin'
    if (tab.requiresDocente) return role === 'docente' || role === 'admin'
    return true
  })

  return (
    <aside className="bg-brand-950 text-brand-100/80 md:w-64 md:min-h-screen md:flex md:flex-col flex-shrink-0">
      <div className="hidden md:flex items-center gap-2.5 px-5 py-5 border-b border-brand-800/60">
        <GraduationCap size={22} className="text-accent-400 shrink-0" />
        <span className="font-semibold text-white tracking-tight">Agente Educativo</span>
      </div>

      <div className="flex md:hidden items-center justify-between px-4 py-3 border-b border-brand-800">
        <div className="flex items-center gap-2">
          <GraduationCap size={20} className="text-accent-400 shrink-0" />
          <span className="font-semibold text-sm text-white">Agente Educativo</span>
        </div>
        {sesion && (
          <button onClick={onLogout} title="Cerrar sesión" className="text-brand-200 hover:text-white p-1.5">
            <LogOut size={18} />
          </button>
        )}
      </div>

      <nav className="flex md:flex-col gap-1 px-2 py-3 md:px-3 overflow-x-auto md:overflow-visible">
        {tabs.map((tab) => (
          <NavItem key={tab.id} tab={tab} active={activeTab === tab.id} onClick={() => onChange(tab.id)} />
        ))}
        {!sesion && (
          <NavItem
            tab={{ id: 'login', label: 'Iniciar sesión', icon: LogIn }}
            active={activeTab === 'login'}
            onClick={() => onChange('login')}
          />
        )}
      </nav>

      <div className="hidden md:block flex-1" />

      {sesion && (
        <div className="hidden md:flex items-center gap-2.5 px-4 py-4 border-t border-brand-800/60">
          <div className="w-9 h-9 rounded-full bg-accent-500 text-brand-950 flex items-center justify-center font-bold text-sm shrink-0">
            {sesion.username.charAt(0).toUpperCase()}
          </div>
          <div className="min-w-0 flex-1">
            <p className="text-sm font-medium text-white truncate">{sesion.username}</p>
            <p className="text-xs text-brand-300">{sesion.role}</p>
          </div>
          <button onClick={onLogout} title="Cerrar sesión" className="text-brand-300 hover:text-white p-1.5 shrink-0">
            <LogOut size={16} />
          </button>
        </div>
      )}
    </aside>
  )
}

function NavItem({ tab, active, onClick }) {
  const Icon = tab.icon
  return (
    <button
      onClick={onClick}
      className={`relative flex items-center gap-3 px-3 py-2.5 rounded-md text-sm font-medium whitespace-nowrap transition-colors ${
        active ? 'bg-brand-800/70 text-white' : 'text-brand-200/70 hover:bg-brand-900/70 hover:text-brand-50'
      }`}
    >
      {active && <span className="absolute left-0 top-1.5 bottom-1.5 w-[3px] rounded-full bg-accent-400 md:block hidden" />}
      <Icon size={18} className="shrink-0" />
      {tab.label}
    </button>
  )
}

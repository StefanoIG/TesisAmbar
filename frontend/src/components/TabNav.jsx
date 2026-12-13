import { Bot, UserRound, Puzzle, GraduationCap, Settings } from 'lucide-react'

const ALL_TABS = [
  { id: 'chat', label: 'Chat', icon: Bot },
  { id: 'estudiante', label: 'Estudiante', icon: UserRound },
  { id: 'integraciones', label: 'Integraciones', icon: Puzzle },
  { id: 'docente', label: 'Docente', icon: GraduationCap, requiresDocente: true },
  { id: 'admin', label: 'Admin', icon: Settings, requiresAdmin: true },
]

export default function TabNav({ activeTab, onChange, role }) {
  const tabs = ALL_TABS.filter((tab) => {
    if (tab.requiresAdmin) return role === 'admin'
    if (tab.requiresDocente) return role === 'docente' || role === 'admin'
    return true
  })

  return (
    <nav className="bg-white rounded-2xl shadow-sm border border-slate-200 max-w-5xl w-full p-1.5 flex gap-1 overflow-x-auto">
      {tabs.map((tab) => {
        const Icon = tab.icon
        const isActive = activeTab === tab.id
        return (
          <button
            key={tab.id}
            onClick={() => onChange(tab.id)}
            className={`flex items-center gap-2 px-4 py-2.5 rounded-xl text-sm font-medium whitespace-nowrap transition-colors ${
              isActive ? 'bg-brand-700 text-white' : 'text-slate-600 hover:bg-slate-100'
            }`}
          >
            <Icon size={16} />
            {tab.label}
          </button>
        )
      })}
    </nav>
  )
}

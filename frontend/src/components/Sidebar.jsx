import { useLayoutEffect, useRef } from 'react'
import {
  Bot,
  TrendingUp,
  KeyRound,
  LayoutDashboard,
  FileQuestion,
  Gamepad2,
  History,
  Upload,
  BookOpen,
  Settings,
  Sparkles,
  LogOut,
} from 'lucide-react'
import { etiquetaRol } from '../formatters.js'
import { animate, DURATION, EASE, prefersReducedMotion, useStagger } from '../motion.js'
import { Badge } from './ui'

const TABS_ESTUDIANTE = [
  { id: 'chat', label: 'Chat', icon: Bot },
  { id: 'progreso', label: 'Mi progreso', icon: TrendingUp },
  { id: 'cursos', label: 'Mis cursos', icon: BookOpen },
  { id: 'unirse', label: 'Unirse a un juego', icon: Gamepad2 },
]

const TABS_DOCENTE = [
  { id: 'panel', label: 'Panel', icon: LayoutDashboard },
  { id: 'cursos', label: 'Cursos', icon: BookOpen },
  { id: 'cuestionarios', label: 'Cuestionarios', icon: FileQuestion },
  { id: 'juego', label: 'Juego en vivo', icon: Gamepad2 },
  { id: 'historial', label: 'Historial de juegos', icon: History },
  { id: 'carga', label: 'Importar notas', icon: Upload },
]

const TAB_ADMIN = { id: 'admin', label: 'Administración', icon: Settings }

export function tabsParaRol(role) {
  if (role === 'admin') return [...TABS_DOCENTE, TAB_ADMIN]
  if (role === 'docente') return TABS_DOCENTE
  return TABS_ESTUDIANTE
}

function Wordmark() {
  return (
    <div className="min-w-0">
      <p className="font-display text-lg font-medium text-ink leading-tight tracking-tight">Agente Educativo</p>
      <p className="text-xs text-ink-muted mt-0.5">Plataforma educativa · ULEAM</p>
    </div>
  )
}

export default function Sidebar({
  activeTab,
  onChange,
  sesion,
  onLogout,
  onCambiarPassword,
  onAbrirAsistente,
  onToggleAsistente,
  asistenteAbierto = false,
}) {
  const tabs = tabsParaRol(sesion.role)
  const visible = sesion.nombre || sesion.username
  const rolTexto = etiquetaRol(sesion.role)
  const manejarAsistente = onToggleAsistente || onAbrirAsistente
  const navRef = useRef(null)
  const aiDotRef = useRef(null)

  useStagger(navRef, '[data-nav-item]', { x: -8, y: 0, step: 30, duration: DURATION.fast }, [sesion.role])

  useLayoutEffect(() => {
    const dot = aiDotRef.current
    if (!dot || prefersReducedMotion()) return undefined
    const anim = animate(dot, {
      scale: [1, 1.35, 1],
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
  }, [asistenteAbierto])

  return (
    <aside className="bg-surface border-b md:border-b-0 md:border-r border-line md:w-64 md:h-screen md:sticky md:top-0 md:flex md:flex-col flex-shrink-0">
      <div className="hidden md:block px-6 pt-7 pb-6">
        <Wordmark />
      </div>

      <div className="flex md:hidden items-center justify-between gap-3 px-4 pt-3 pb-1">
        <Wordmark />
        <div className="flex items-center gap-2 min-w-0">
          <div className="text-right min-w-0">
            <p className="text-xs font-medium text-ink truncate max-w-[120px]">{visible}</p>
            <Badge tone="moss" className="mt-0.5">
              {rolTexto}
            </Badge>
          </div>
          <div className="flex items-center gap-0.5 shrink-0">
            {manejarAsistente && (
              <button
                type="button"
                onClick={manejarAsistente}
                title="Asistente educativo"
                aria-label="Asistente educativo"
                aria-expanded={asistenteAbierto}
                className={`inline-flex items-center gap-1 px-2 py-1.5 mr-0.5 rounded-lg text-xs font-medium border transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-moss-300 ${
                  asistenteAbierto
                    ? 'bg-moss-900 text-paper border-moss-900'
                    : 'bg-moss-50/70 text-moss-800 border-moss-200 hover:bg-moss-50'
                }`}
              >
                <Sparkles size={14} className={asistenteAbierto ? 'text-ochre' : 'text-ochre-600'} />
                <span>Asistente</span>
              </button>
            )}
            <button
              onClick={onCambiarPassword}
              title="Cambiar contraseña"
              aria-label="Cambiar contraseña"
              className="text-ink-muted hover:text-ink p-1.5 rounded-lg focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-moss-300"
            >
              <KeyRound size={18} />
            </button>
            <button
              onClick={onLogout}
              title="Cerrar sesión"
              aria-label="Cerrar sesión"
              className="text-ink-muted hover:text-ink p-1.5 rounded-lg focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-moss-300"
            >
              <LogOut size={18} />
            </button>
          </div>
        </div>
      </div>

      <nav ref={navRef} aria-label="Principal" className="flex md:flex-col gap-1 px-3 py-3 overflow-x-auto md:overflow-visible">
        {tabs.map((tab) => (
          <NavItem key={tab.id} tab={tab} active={activeTab === tab.id} onClick={() => onChange(tab.id)} />
        ))}
      </nav>

      <div className="hidden md:block flex-1" />

      {manejarAsistente && (
        <div className="hidden md:block px-3 pb-3">
          <button
            type="button"
            onClick={manejarAsistente}
            aria-expanded={asistenteAbierto}
            className={`w-full flex items-center justify-between gap-2 px-3 py-2 rounded-lg text-sm font-medium border transition-[color,background-color,border-color,transform] duration-150 active:scale-[0.98] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-moss-300 ${
              asistenteAbierto
                ? 'bg-moss-900 text-paper border-moss-900'
                : 'bg-paper/80 text-ink border-line hover:bg-moss-50 hover:border-moss-200 hover:text-moss-800'
            }`}
          >
            <span className="inline-flex items-center gap-2.5 min-w-0">
              <span className="relative inline-flex shrink-0">
                <Sparkles size={16} className={asistenteAbierto ? 'text-ochre' : 'text-ochre-600'} />
                <span
                  ref={aiDotRef}
                  aria-hidden="true"
                  className={`absolute -top-0.5 -right-0.5 w-1.5 h-1.5 rounded-full ${
                    asistenteAbierto ? 'bg-ochre' : 'bg-moss-500'
                  }`}
                />
              </span>
              <span className="truncate">Asistente</span>
            </span>
            <span className={`text-[11px] font-medium ${asistenteAbierto ? 'text-paper/75' : 'text-ink-faint'}`}>
              {asistenteAbierto ? 'Abierto' : 'Abrir'}
            </span>
          </button>
        </div>
      )}

      <div className="hidden md:block border-t border-line px-5 py-4">
        <div className="flex items-center gap-3">
          <div className="w-8 h-8 rounded-full bg-moss-50 border border-moss-200 text-moss-700 flex items-center justify-center font-medium text-sm shrink-0">
            {visible.charAt(0).toUpperCase()}
          </div>
          <div className="min-w-0 flex-1">
            <p className="text-sm font-medium text-ink truncate">{visible}</p>
            {sesion.nombre && <p className="text-xs text-ink-muted truncate">@{sesion.username}</p>}
            <Badge tone="moss" className="mt-1">
              {rolTexto}
            </Badge>
          </div>
          <button
            onClick={onLogout}
            title="Cerrar sesión"
            aria-label="Cerrar sesión"
            className="text-ink-muted hover:text-ink p-1.5 shrink-0 rounded-lg focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-moss-300"
          >
            <LogOut size={16} />
          </button>
        </div>
        <button
          onClick={onCambiarPassword}
          className="mt-3 inline-flex items-center gap-1.5 text-xs font-medium text-ink-muted hover:text-ink rounded-lg focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-moss-300"
        >
          <KeyRound size={13} />
          Cambiar contraseña
        </button>
      </div>
    </aside>
  )
}

function NavItem({ tab, active, onClick }) {
  const Icon = tab.icon
  const barRef = useRef(null)

  useLayoutEffect(() => {
    const bar = barRef.current
    if (!active || !bar || prefersReducedMotion()) return undefined
    const anim = animate(bar, {
      scaleY: [0, 1],
      opacity: [0, 1],
      duration: DURATION.fast,
      ease: EASE.out,
    })
    return () => {
      try {
        anim.revert()
      } catch {
        // ignore
      }
    }
  }, [active])

  return (
    <button
      data-nav-item=""
      onClick={onClick}
      aria-current={active ? 'page' : undefined}
      className={`relative flex items-center gap-3 px-3 py-2 rounded-lg text-sm font-medium whitespace-nowrap transition-[color,background-color,transform] duration-150 active:scale-[0.98] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-moss-300 ${
        active ? 'bg-moss-50 text-moss-700' : 'text-ink-muted hover:bg-paper hover:text-ink'
      }`}
    >
      {active && (
        <span
          ref={barRef}
          style={{ transformOrigin: 'center' }}
          className="absolute left-0 top-1.5 bottom-1.5 w-0.5 rounded-full bg-moss-500 hidden md:block"
        />
      )}
      <Icon size={17} className="shrink-0" />
      {tab.label}
    </button>
  )
}

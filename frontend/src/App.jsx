import { useEffect, useState } from 'react'
import { AlertTriangle } from 'lucide-react'
import { useSesion } from './hooks.js'
import Landing from './components/Landing.jsx'
import Sidebar, { tabsParaRol } from './components/Sidebar.jsx'
import Spinner from './components/Spinner.jsx'
import ChatTab from './components/ChatTab.jsx'
import EstudianteTab from './components/EstudianteTab.jsx'
import UnirseTab from './components/UnirseTab.jsx'
import DocenteTab from './components/DocenteTab.jsx'
import CuestionariosTab from './components/CuestionariosTab.jsx'
import JuegoEnVivoTab from './components/JuegoEnVivoTab.jsx'
import HistorialJuegosTab from './components/HistorialJuegosTab.jsx'
import CargaMasivaTab from './components/CargaMasivaTab.jsx'
import CursosTab from './components/CursosTab.jsx'
import MisCursosTab from './components/MisCursosTab.jsx'
import { PanelCambiarPassword, PasswordForzada } from './components/CambiarPassword.jsx'
import AdminTab from './components/AdminTab.jsx'
import JuegoJugador from './components/JuegoJugador.jsx'
import { Button, Notice, PageHeader } from './components/ui'

const TAB_TITLES = {
  chat: 'Chat',
  progreso: 'Mi progreso',
  unirse: 'Unirse a un juego',
  cursos: 'Cursos',
  panel: 'Panel docente',
  cuestionarios: 'Cuestionarios',
  juego: 'Juego en vivo',
  historial: 'Historial de juegos',
  carga: 'Carga masiva',
  admin: 'Administración',
}

// Pantalla pública del jugador: /juego/<pin> (o ?pin=<pin> como alternativa).
function detectarPinJuego() {
  const match = window.location.pathname.match(/^\/juego\/([^/]+)\/?$/)
  if (match) return decodeURIComponent(match[1]).trim().toUpperCase()
  const pin = new URLSearchParams(window.location.search).get('pin')
  return pin ? pin.trim().toUpperCase() : null
}

// Pestaña inicial: ?tab=<id> si es válida para el rol (ej. el enlace "Ver mi progreso" del jugador).
function tabInicial(role) {
  const pedida = new URLSearchParams(window.location.search).get('tab')
  if (pedida && tabsParaRol(role).some((tab) => tab.id === pedida)) return pedida
  return role === 'estudiante' ? 'chat' : 'panel'
}

export default function App() {
  const { sesion, validando, aviso, limpiarAviso, iniciar, cerrar, expirada } = useSesion()
  const pinJuego = detectarPinJuego()

  useEffect(() => {
    if (!aviso) return undefined
    const timer = setTimeout(limpiarAviso, 5000)
    return () => clearTimeout(timer)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [aviso])

  if (validando) {
    return (
      <div className="min-h-screen bg-paper flex items-center justify-center">
        <Spinner label="Cargando..." size="lg" />
      </div>
    )
  }

  const toast = aviso && (
    <div
      role="alert"
      className="fixed top-4 right-4 z-50 bg-surface border border-ochre/50 text-ink rounded-lg shadow-float px-4 py-3 flex items-center gap-2 text-sm max-w-sm"
    >
      <AlertTriangle size={16} className="shrink-0 text-ochre-600" />
      <span>{aviso}</span>
    </div>
  )

  if (sesion?.debe_cambiar_password) {
    return (
      <>
        {toast}
        <PasswordForzada
          sesion={sesion}
          onSesionExpirada={expirada}
          onListo={() => iniciar({ ...sesion, debe_cambiar_password: false })}
          onLogout={cerrar}
        />
      </>
    )
  }

  if (pinJuego) {
    return (
      <>
        {toast}
        <JuegoJugador pin={pinJuego} sesion={sesion} onSesion={iniciar} />
      </>
    )
  }

  if (!sesion) {
    return (
      <>
        {toast}
        <Landing onSesion={iniciar} />
      </>
    )
  }

  return (
    <>
      {toast}
      <AppAutenticada key={sesion.token} sesion={sesion} onLogout={cerrar} onSesionExpirada={expirada} />
    </>
  )
}

function AppAutenticada({ sesion, onLogout, onSesionExpirada }) {
  const [activeTab, setActiveTab] = useState(() => tabInicial(sesion.role))
  const [editorSucio, setEditorSucio] = useState(false)
  const [destinoPendiente, setDestinoPendiente] = useState(null)
  const [verPassword, setVerPassword] = useState(false)

  // Si la pestaña activa no existe para este rol, volver a la inicial.
  useEffect(() => {
    if (!tabsParaRol(sesion.role).some((tab) => tab.id === activeTab)) setActiveTab(tabInicial(sesion.role))
  }, [sesion.role, activeTab])

  // Aviso nativo al cerrar o recargar la página con cambios sin guardar.
  useEffect(() => {
    if (!editorSucio) return undefined
    const handler = (event) => {
      event.preventDefault()
      event.returnValue = ''
    }
    window.addEventListener('beforeunload', handler)
    return () => window.removeEventListener('beforeunload', handler)
  }, [editorSucio])

  function navegar(tab) {
    if (tab === activeTab) return
    if (editorSucio && activeTab === 'cuestionarios') {
      setDestinoPendiente(tab)
      return
    }
    setActiveTab(tab)
  }

  function salirSinGuardar() {
    setEditorSucio(false)
    setActiveTab(destinoPendiente)
    setDestinoPendiente(null)
  }

  const esDocente = sesion.role === 'docente' || sesion.role === 'admin'

  return (
    <div className="min-h-screen flex flex-col md:flex-row bg-paper">
      <Sidebar activeTab={activeTab} onChange={navegar} sesion={sesion} onLogout={onLogout} onCambiarPassword={() => setVerPassword(true)} />
      {verPassword && (
        <PanelCambiarPassword sesion={sesion} onSesionExpirada={onSesionExpirada} onCerrar={() => setVerPassword(false)} />
      )}

      <div className="flex-1 flex flex-col min-w-0">
        <main className="flex-1 px-5 py-8 md:px-10 md:py-12">
          <div className="max-w-5xl mx-auto flex flex-col gap-8">
            <PageHeader eyebrow={sesion.role} title={activeTab === 'cursos' && sesion.role === 'estudiante' ? 'Mis cursos' : TAB_TITLES[activeTab] || ''} />

            {destinoPendiente && (
              <Notice tone="warning" icon={AlertTriangle}>
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <span>Tienes cambios sin guardar en el cuestionario. Si sales ahora, se perderán.</span>
                  <span className="flex gap-2">
                    <Button size="sm" variant="secondary" onClick={() => setDestinoPendiente(null)}>
                      Seguir editando
                    </Button>
                    <Button size="sm" variant="danger" onClick={salirSinGuardar}>
                      Salir sin guardar
                    </Button>
                  </span>
                </div>
              </Notice>
            )}

            {activeTab === 'chat' && sesion.role === 'estudiante' && (
              <ChatTab sesion={sesion} onSesionExpirada={onSesionExpirada} />
            )}
            {activeTab === 'progreso' && sesion.role === 'estudiante' && (
              <EstudianteTab sesion={sesion} onSesionExpirada={onSesionExpirada} />
            )}
            {activeTab === 'cursos' && sesion.role === 'estudiante' && (
              <MisCursosTab sesion={sesion} onSesionExpirada={onSesionExpirada} />
            )}
            {activeTab === 'unirse' && sesion.role === 'estudiante' && <UnirseTab />}

            {esDocente && activeTab === 'panel' && <DocenteTab sesion={sesion} onSesionExpirada={onSesionExpirada} />}
            {esDocente && activeTab === 'cursos' && <CursosTab sesion={sesion} onSesionExpirada={onSesionExpirada} />}
            {esDocente && activeTab === 'cuestionarios' && (
              <CuestionariosTab sesion={sesion} onSesionExpirada={onSesionExpirada} onDirtyChange={setEditorSucio} />
            )}
            {esDocente && activeTab === 'juego' && (
              <JuegoEnVivoTab sesion={sesion} onSesionExpirada={onSesionExpirada} onVerHistorial={() => navegar('historial')} />
            )}
            {esDocente && activeTab === 'historial' && (
              <HistorialJuegosTab sesion={sesion} onSesionExpirada={onSesionExpirada} />
            )}
            {esDocente && activeTab === 'carga' && <CargaMasivaTab sesion={sesion} onSesionExpirada={onSesionExpirada} />}
            {activeTab === 'admin' && sesion.role === 'admin' && (
              <AdminTab sesion={sesion} onSesionExpirada={onSesionExpirada} />
            )}
          </div>
        </main>
      </div>
    </div>
  )
}

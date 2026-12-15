import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { AlertTriangle, X } from 'lucide-react'
import { useSesion } from './hooks.js'
import { etiquetaRol } from './formatters.js'
import { animate, DURATION, EASE, prefersReducedMotion, useEntrance, usePresence } from './motion.js'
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
import AsistenteDrawer from './components/AsistenteDrawer.jsx'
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
  carga: 'Importar notas',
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

function SessionToast({ aviso, onClose }) {
  const { mounted } = usePresence(Boolean(aviso), DURATION.fast)
  const lastAvisoRef = useRef(aviso)
  if (aviso) lastAvisoRef.current = aviso

  const boxRef = useRef(null)
  const barRef = useRef(null)

  useLayoutEffect(() => {
    const box = boxRef.current
    if (!mounted || !box || prefersReducedMotion()) return undefined
    const anim = animate(box, aviso
      ? { opacity: [0, 1], translateY: [-10, 0], scale: [0.97, 1], duration: DURATION.fast, ease: EASE.out }
      : { opacity: [1, 0], translateY: [0, -8], scale: [1, 0.97], duration: DURATION.fast, ease: EASE.in }
    )
    return () => {
      try {
        anim.cancel()
      } catch {
        // ignore
      }
    }
  }, [aviso, mounted])

  useLayoutEffect(() => {
    const bar = barRef.current
    if (!aviso || !bar || prefersReducedMotion()) return undefined
    const anim = animate(bar, {
      scaleX: [1, 0],
      duration: 5000,
      ease: EASE.linear,
    })
    return () => {
      try {
        anim.cancel()
      } catch {
        // ignore
      }
    }
  }, [aviso])

  if (!mounted) return null

  return (
    <div
      ref={boxRef}
      role="alert"
      className="fixed top-4 right-4 z-50 overflow-hidden bg-surface border border-ochre/50 text-ink rounded-lg shadow-float px-4 py-3 flex items-center gap-2.5 text-sm max-w-sm"
    >
      <AlertTriangle size={16} className="shrink-0 text-ochre-600" />
      <span className="flex-1">{aviso || lastAvisoRef.current}</span>
      <button
        type="button"
        onClick={onClose}
        aria-label="Cerrar aviso"
        className="text-ink-muted hover:text-ink p-0.5 rounded focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-moss-300"
      >
        <X size={15} />
      </button>
      <span
        ref={barRef}
        aria-hidden="true"
        style={{ transformOrigin: 'left' }}
        className="absolute bottom-0 left-0 right-0 h-0.5 bg-ochre/70"
      />
    </div>
  )
}

function TabStage({ children }) {
  const stageRef = useRef(null)
  useEntrance(stageRef, { y: 8, duration: DURATION.fast, ease: EASE.out }, [])
  return (
    <div ref={stageRef} className="flex flex-col gap-6">
      {children}
    </div>
  )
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

  const toast = <SessionToast aviso={aviso} onClose={limpiarAviso} />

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
        <JuegoJugador pin={pinJuego} sesion={sesion} onSesion={iniciar} onLogout={cerrar} />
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
  const [juegoActivo, setJuegoActivo] = useState(false)
  const [credencialesPendientes, setCredencialesPendientes] = useState(false)
  const [destinoPendiente, setDestinoPendiente] = useState(null) // { tab, motivo }
  const [verPassword, setVerPassword] = useState(false)
  const [asistenteAbierto, setAsistenteAbierto] = useState(false)
  const [asistenteExpandido, setAsistenteExpandido] = useState(false)
  const [llmConfigVersion, setLlmConfigVersion] = useState(0)

  // Si la pestaña activa no existe para este rol, volver a la inicial.
  useEffect(() => {
    if (!tabsParaRol(sesion.role).some((tab) => tab.id === activeTab)) {
      setActiveTab(tabInicial(sesion.role))
    }
  }, [sesion.role, activeTab])

  // Sincronizar ?tab=<id> con la URL para conservar la pestaña al recargar.
  useEffect(() => {
    try {
      const url = new URL(window.location.href)
      if (url.searchParams.get('tab') !== activeTab) {
        url.searchParams.set('tab', activeTab)
        window.history.replaceState(null, '', `${url.pathname}${url.search}${url.hash}`)
      }
    } catch {
      // ignore
    }
  }, [activeTab])

  useEffect(() => {
    const onPopState = () => {
      setActiveTab(tabInicial(sesion.role))
    }
    window.addEventListener('popstate', onPopState)
    return () => window.removeEventListener('popstate', onPopState)
  }, [sesion.role])

  // Aviso nativo al cerrar o recargar la página con cambios sin guardar o partida en curso.
  const requiereConfirmacionSalida = editorSucio || juegoActivo || credencialesPendientes
  useEffect(() => {
    if (!requiereConfirmacionSalida) return undefined
    const handler = (event) => {
      event.preventDefault()
      event.returnValue = ''
    }
    window.addEventListener('beforeunload', handler)
    return () => window.removeEventListener('beforeunload', handler)
  }, [requiereConfirmacionSalida])

  function navegar(tab) {
    if (tab === activeTab) return
    if (editorSucio && activeTab === 'cuestionarios') {
      setDestinoPendiente({ tab, motivo: 'editor' })
      return
    }
    if (juegoActivo && activeTab === 'juego') {
      setDestinoPendiente({ tab, motivo: 'juego' })
      return
    }
    if (credencialesPendientes && activeTab === 'cursos') {
      setDestinoPendiente({ tab, motivo: 'credenciales' })
      return
    }
    setDestinoPendiente(null)
    setActiveTab(tab)
  }

  function confirmarSalida() {
    if (!destinoPendiente) return
    if (destinoPendiente.motivo === 'editor') setEditorSucio(false)
    if (destinoPendiente.motivo === 'juego') setJuegoActivo(false)
    if (destinoPendiente.motivo === 'credenciales') setCredencialesPendientes(false)
    setActiveTab(destinoPendiente.tab)
    setDestinoPendiente(null)
  }

  const esDocente = sesion.role === 'docente' || sesion.role === 'admin'
  const seccionTitulo = activeTab === 'cursos' && sesion.role === 'estudiante' ? 'Mis cursos' : TAB_TITLES[activeTab] || ''

  const textoGuardia =
    destinoPendiente?.motivo === 'juego'
      ? {
          mensaje: 'Tienes una partida en vivo abierta. Si cambias de sección ahora, te desconectarás de la consola del host.',
          quedarse: 'Volver a la partida',
          salir: 'Salir de todas formas',
        }
      : destinoPendiente?.motivo === 'credenciales'
        ? {
            mensaje: 'Aún no descargas las credenciales de los estudiantes cargados. Solo se pueden bajar una vez.',
            quedarse: 'Quedarme y descargar',
            salir: 'Salir sin descargar',
          }
        : {
            mensaje: 'Tienes cambios sin guardar en el cuestionario. Si sales ahora, se perderán.',
            quedarse: 'Seguir editando',
            salir: 'Salir sin guardar',
          }

  return (
    <div className="min-h-screen flex flex-col md:flex-row bg-paper">
      <Sidebar
        activeTab={activeTab}
        onChange={navegar}
        sesion={sesion}
        onLogout={onLogout}
        onCambiarPassword={() => setVerPassword(true)}
        asistenteAbierto={asistenteAbierto}
        onAbrirAsistente={() => setAsistenteAbierto(true)}
        onToggleAsistente={() => setAsistenteAbierto((prev) => !prev)}
      />
      <PanelCambiarPassword
        abierto={verPassword}
        sesion={sesion}
        onSesionExpirada={onSesionExpirada}
        onCerrar={() => setVerPassword(false)}
      />

      <div
        className={`flex-1 flex flex-col min-w-0 transition-[padding] duration-200 ${
          asistenteAbierto ? (asistenteExpandido ? 'lg:pr-[420px] xl:pr-[560px]' : 'lg:pr-[420px]') : ''
        }`}
      >
        <main className="flex-1 px-5 py-8 md:px-10 md:py-12">
          <div className="max-w-5xl mx-auto flex flex-col gap-8">
            <PageHeader
              eyebrow={etiquetaRol(sesion.role)}
              title={seccionTitulo}
            />

            {destinoPendiente && (
              <Notice tone="warning" icon={AlertTriangle}>
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <span>{textoGuardia.mensaje}</span>
                  <span className="flex gap-2">
                    <Button size="sm" variant="secondary" onClick={() => setDestinoPendiente(null)}>
                      {textoGuardia.quedarse}
                    </Button>
                    <Button size="sm" variant="danger" onClick={confirmarSalida}>
                      {textoGuardia.salir}
                    </Button>
                  </span>
                </div>
              </Notice>
            )}

            <TabStage key={activeTab}>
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
              {esDocente && activeTab === 'cursos' && (
                <CursosTab
                  sesion={sesion}
                  onSesionExpirada={onSesionExpirada}
                  onCredencialesPendientes={setCredencialesPendientes}
                />
              )}
              {esDocente && activeTab === 'cuestionarios' && (
                <CuestionariosTab sesion={sesion} onSesionExpirada={onSesionExpirada} onDirtyChange={setEditorSucio} />
              )}
              {esDocente && activeTab === 'juego' && (
                <JuegoEnVivoTab
                  sesion={sesion}
                  onSesionExpirada={onSesionExpirada}
                  onVerHistorial={() => navegar('historial')}
                  onJuegoActivoChange={setJuegoActivo}
                />
              )}
              {esDocente && activeTab === 'historial' && (
                <HistorialJuegosTab sesion={sesion} onSesionExpirada={onSesionExpirada} />
              )}
              {esDocente && activeTab === 'carga' && <CargaMasivaTab sesion={sesion} onSesionExpirada={onSesionExpirada} />}
              {activeTab === 'admin' && sesion.role === 'admin' && (
                <AdminTab
                  sesion={sesion}
                  onSesionExpirada={onSesionExpirada}
                  onAbrirAsistente={() => setAsistenteAbierto(true)}
                  onLlmConfigGuardada={() => setLlmConfigVersion((v) => v + 1)}
                />
              )}
            </TabStage>
          </div>
        </main>
      </div>

      <AsistenteDrawer
        sesion={sesion}
        seccionActual={activeTab}
        seccionTitulo={seccionTitulo}
        abierto={asistenteAbierto}
        onToggle={() => setAsistenteAbierto((prev) => !prev)}
        onCerrar={() => setAsistenteAbierto(false)}
        onSesionExpirada={onSesionExpirada}
        configVersion={llmConfigVersion}
        onExpandidoChange={setAsistenteExpandido}
      />
    </div>
  )
}

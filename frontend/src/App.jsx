import { useEffect, useState } from 'react'
import { AlertTriangle } from 'lucide-react'
import { API_BASE, cargarSesionGuardada, guardarSesion, limpiarSesionGuardada } from './api.js'
import Login from './components/Login.jsx'
import Sidebar from './components/Sidebar.jsx'
import ChatTab from './components/ChatTab.jsx'
import EstudianteTab from './components/EstudianteTab.jsx'
import IntegracionesTab from './components/IntegracionesTab.jsx'
import DocenteTab from './components/DocenteTab.jsx'
import AdminTab from './components/AdminTab.jsx'

const TAB_TITLES = {
  chat: 'Chat',
  estudiante: 'Estudiante',
  integraciones: 'Integraciones',
  docente: 'Panel docente',
  admin: 'Panel admin',
  login: 'Iniciar sesión',
}

export default function App() {
  const [sesion, setSesion] = useState(null)
  const [activeTab, setActiveTab] = useState('chat')
  const [studentId, setStudentId] = useState('A01')
  const [nombre, setNombre] = useState('')
  const [toast, setToast] = useState(null)

  useEffect(() => {
    setSesion(cargarSesionGuardada())
  }, [])

  function onLogin(data) {
    guardarSesion(data)
    setSesion({ token: data.token, role: data.role, username: data.username })
    setActiveTab('chat')
  }

  async function onLogout() {
    if (sesion) {
      try {
        await fetch(`${API_BASE}/auth/logout`, {
          method: 'POST',
          headers: { Authorization: `Bearer ${sesion.token}` },
        })
      } catch (error) {
        console.warn('Error al cerrar sesión en el servidor:', error)
      }
    }
    limpiarSesionGuardada()
    setSesion(null)
  }

  function onSesionExpirada() {
    limpiarSesionGuardada()
    setSesion(null)
    setToast('Tu sesión expiró. Volvé a iniciar sesión.')
  }

  // Si el usuario pierde el rol que requería la tab activa (ej. logout), volver a chat.
  useEffect(() => {
    if (!sesion && (activeTab === 'docente' || activeTab === 'admin' || activeTab === 'integraciones')) {
      setActiveTab('chat')
    }
    if (sesion && sesion.role !== 'admin' && activeTab === 'admin') {
      setActiveTab('chat')
    }
    if (sesion && activeTab === 'login') {
      setActiveTab('chat')
    }
  }, [sesion, activeTab])

  useEffect(() => {
    if (!toast) return
    const timer = setTimeout(() => setToast(null), 5000)
    return () => clearTimeout(timer)
  }, [toast])

  return (
    <div className="min-h-screen flex flex-col md:flex-row bg-stone-100">
      {toast && (
        <div className="fixed top-4 right-4 z-50 bg-amber-50 border border-amber-300 text-amber-800 rounded-lg shadow-md px-4 py-3 flex items-center gap-2 text-sm max-w-sm">
          <AlertTriangle size={18} className="shrink-0" />
          <span>{toast}</span>
        </div>
      )}

      <Sidebar activeTab={activeTab} onChange={setActiveTab} role={sesion?.role} sesion={sesion} onLogout={onLogout} />

      <div className="flex-1 flex flex-col min-w-0">
        <header className="bg-white border-b border-stone-200 px-5 md:px-8 py-4">
          <p className="text-xs font-semibold text-brand-600 uppercase tracking-wider mb-0.5">
            {sesion ? sesion.role : 'Acceso público'}
          </p>
          <h1 className="text-xl font-semibold text-stone-800">{TAB_TITLES[activeTab] || ''}</h1>
        </header>

        <main className="flex-1 p-5 md:p-8">
          <div className="max-w-4xl">
            {activeTab === 'login' && !sesion && <Login onLogin={onLogin} />}
            {activeTab === 'chat' && (
              <ChatTab studentId={studentId} setStudentId={setStudentId} nombre={nombre} setNombre={setNombre} />
            )}
            {activeTab === 'estudiante' && (
              <EstudianteTab
                studentId={studentId}
                setStudentId={setStudentId}
                nombre={nombre}
                setNombre={setNombre}
              />
            )}
            {activeTab === 'integraciones' && sesion && (sesion.role === 'docente' || sesion.role === 'admin') && (
              <IntegracionesTab
                studentId={studentId}
                nombre={nombre}
                sesion={sesion}
                onSesionExpirada={onSesionExpirada}
              />
            )}
            {activeTab === 'docente' && sesion && (sesion.role === 'docente' || sesion.role === 'admin') && (
              <DocenteTab sesion={sesion} onSesionExpirada={onSesionExpirada} />
            )}
            {activeTab === 'admin' && sesion && sesion.role === 'admin' && (
              <AdminTab sesion={sesion} onSesionExpirada={onSesionExpirada} />
            )}
          </div>
        </main>
      </div>
    </div>
  )
}

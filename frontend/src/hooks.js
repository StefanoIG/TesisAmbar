import { useCallback, useEffect, useState } from 'react'
import { Circle, Diamond, Square, Triangle } from 'lucide-react'
import {
  API_BASE,
  cargarSesionGuardada,
  guardarSesion,
  limpiarSesionGuardada,
  validarSesion,
} from './api.js'

// Sesión única de la app: { token, role, username, nombre, student_id } o null.
// Al cargar valida el token guardado con /auth/me (401 -> se descarta; sin red -> se conserva).
export function useSesion() {
  const [sesion, setSesion] = useState(cargarSesionGuardada)
  const [validando, setValidando] = useState(() => !!cargarSesionGuardada())
  const [aviso, setAviso] = useState(null)

  useEffect(() => {
    const guardada = cargarSesionGuardada()
    if (!guardada) {
      setValidando(false)
      return undefined
    }
    let cancelado = false
    validarSesion(guardada)
      .then((valida) => {
        if (cancelado) return
        if (valida) {
          guardarSesion(valida)
          setSesion(valida)
        } else {
          limpiarSesionGuardada()
          setSesion(null)
        }
      })
      .catch(() => {})
      .finally(() => {
        if (!cancelado) setValidando(false)
      })
    return () => {
      cancelado = true
    }
  }, [])

  const iniciar = useCallback((nueva) => {
    guardarSesion(nueva)
    setSesion(nueva)
    setAviso(null)
  }, [])

  const cerrar = useCallback(async () => {
    const actual = cargarSesionGuardada()
    if (actual) {
      try {
        await fetch(`${API_BASE}/auth/logout`, { method: 'POST', headers: { Authorization: `Bearer ${actual.token}` } })
      } catch (error) {
        console.warn('Error al cerrar sesión en el servidor:', error)
      }
    }
    limpiarSesionGuardada()
    setSesion(null)
  }, [])

  const expirada = useCallback(() => {
    limpiarSesionGuardada()
    setSesion(null)
    setAviso('Tu sesión expiró. Vuelve a iniciar sesión.')
  }, [])

  return { sesion, validando, aviso, limpiarAviso: () => setAviso(null), iniciar, cerrar, expirada }
}

// Segundos restantes hasta `deadline` (ms epoch). null si no hay deadline.
export function useCuentaRegresiva(deadline) {
  const calcular = () => (deadline ? Math.max(0, Math.ceil((deadline - Date.now()) / 1000)) : null)
  const [segundos, setSegundos] = useState(calcular)

  useEffect(() => {
    setSegundos(calcular())
    if (!deadline) return undefined
    const interval = setInterval(() => {
      const restante = Math.max(0, Math.ceil((deadline - Date.now()) / 1000))
      setSegundos(restante)
      if (restante === 0) clearInterval(interval)
    }, 250)
    return () => clearInterval(interval)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [deadline])

  return segundos
}

// Opciones del juego: color + forma geométrica (no depender solo del color).
// Clases literales para que Tailwind las detecte. El ocre usa texto oscuro para cumplir contraste AA.
export const OPCIONES_JUEGO = [
  { bg: 'bg-clay-500', hover: 'hover:bg-clay-600', text: 'text-white', Icon: Triangle },
  { bg: 'bg-moss-500', hover: 'hover:bg-moss-600', text: 'text-white', Icon: Circle },
  { bg: 'bg-[#B8912A]', hover: 'hover:bg-[#A48224]', text: 'text-ink', Icon: Square },
  { bg: 'bg-plum', hover: 'hover:bg-[#5E4169]', text: 'text-white', Icon: Diamond },
]
export const LETRAS_OPCION = ['A', 'B', 'C', 'D']

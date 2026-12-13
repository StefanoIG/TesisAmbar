// Fetch wrapper: base URL, manejo de token de sesión, y notificación de sesión expirada.

// Configurable por entorno (frontend/.env, variable VITE_API_BASE) en vez de quedar
// quemada en el código fuente — así cambiar de backend no requiere tocar ni recompilar nada
// manualmente más que la build, y el valor real de despliegue no vive versionado en git.
export const API_BASE = import.meta.env.VITE_API_BASE || 'http://127.0.0.1:8000'

const SESSION_KEYS = {
  token: 'authToken',
  role: 'authRole',
  username: 'authUsername',
}

export function cargarSesionGuardada() {
  try {
    const token = localStorage.getItem(SESSION_KEYS.token)
    const role = localStorage.getItem(SESSION_KEYS.role)
    const username = localStorage.getItem(SESSION_KEYS.username)
    if (token && role && username) {
      return { token, role, username }
    }
  } catch (error) {
    console.warn('localStorage no disponible:', error)
  }
  return null
}

export function guardarSesion(sesion) {
  try {
    localStorage.setItem(SESSION_KEYS.token, sesion.token)
    localStorage.setItem(SESSION_KEYS.role, sesion.role)
    localStorage.setItem(SESSION_KEYS.username, sesion.username)
  } catch (error) {
    console.warn('No se pudo guardar la sesión en localStorage:', error)
  }
}

export function limpiarSesionGuardada() {
  try {
    localStorage.removeItem(SESSION_KEYS.token)
    localStorage.removeItem(SESSION_KEYS.role)
    localStorage.removeItem(SESSION_KEYS.username)
  } catch (error) {
    console.warn('No se pudo limpiar localStorage:', error)
  }
}

// fetch autenticado con el token de sesión; si el backend devuelve 401,
// llama a onSesionExpirada (provisto por el caller) para cerrar la sesión local.
export async function fetchConSesion(url, options = {}, token, onSesionExpirada) {
  const headers = Object.assign({}, options.headers, {
    Authorization: `Bearer ${token || ''}`,
  })
  const response = await fetch(url, { ...options, headers })
  if (response.status === 401 && onSesionExpirada) {
    onSesionExpirada()
  }
  return response
}

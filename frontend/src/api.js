// Fetch wrapper: base URL, sesión (token + rol + datos de cuenta) y descargas autenticadas.

// Configurable por entorno (frontend/.env, variable VITE_API_BASE).
// Vacío por defecto: usa el mismo origen (producción servida por FastAPI o proxy de Vite en desarrollo).
export const API_BASE = (import.meta.env.VITE_API_BASE || '').trim().replace(/\/+$/, '')

// URL base de WebSocket derivada de API_BASE (http -> ws, https -> wss) o del host actual.
export const WS_BASE = /^https?:\/\//i.test(API_BASE)
  ? API_BASE.replace(/^http/i, 'ws')
  : typeof window !== 'undefined'
    ? `${window.location.protocol === 'https:' ? 'wss:' : 'ws:'}//${window.location.host}`
    : ''

const SESSION_KEY = 'authSession'

// Sesión: { token, role, username, nombre, student_id }. nombre/student_id solo existen para estudiantes.
function normalizarSesion(data) {
  return {
    token: data.token,
    role: data.role,
    username: data.username,
    nombre: data.nombre || null,
    student_id: data.student_id || null,
    debe_cambiar_password: !!data.debe_cambiar_password,
  }
}

export function cargarSesionGuardada() {
  try {
    const raw = localStorage.getItem(SESSION_KEY)
    if (!raw) return null
    const data = JSON.parse(raw)
    if (data && data.token && data.role && data.username) return normalizarSesion(data)
  } catch (error) {
    console.warn('No se pudo leer la sesión guardada:', error)
  }
  return null
}

export function guardarSesion(sesion) {
  try {
    localStorage.setItem(SESSION_KEY, JSON.stringify(normalizarSesion(sesion)))
  } catch (error) {
    console.warn('No se pudo guardar la sesión en localStorage:', error)
  }
}

export function limpiarSesionGuardada() {
  try {
    localStorage.removeItem(SESSION_KEY)
  } catch (error) {
    console.warn('No se pudo limpiar localStorage:', error)
  }
}

// Extrae un mensaje legible de una respuesta de error del backend (detail string o lista de validación).
export async function mensajeDeError(response, porDefecto) {
  const detalle = await response.json().catch(() => null)
  const d = detalle?.detail
  if (typeof d === 'string') return d
  if (Array.isArray(d) && d.length > 0) return d.map((e) => e.msg).filter(Boolean).join('. ')
  return porDefecto || `Error: ${response.status}`
}

// Login o registro público. Devuelve la sesión normalizada o lanza Error con mensaje en español.
export async function autenticar(modo, datos) {
  const esRegistro = modo === 'registro'
  const response = await fetch(`${API_BASE}/auth/${esRegistro ? 'registro' : 'login'}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(
      esRegistro
        ? {
            nombre: datos.nombre,
            usuario: datos.usuario,
            password: datos.password,
            ...(datos.codigoCurso ? { codigo_curso: datos.codigoCurso } : {}),
          }
        : { username: datos.usuario, password: datos.password }
    ),
  })
  if (!response.ok) {
    if (response.status === 401) throw new Error('Usuario o contraseña incorrectos.')
    if (response.status === 409) throw new Error('Ese nombre de usuario ya está en uso.')
    throw new Error(await mensajeDeError(response))
  }
  return normalizarSesion(await response.json())
}

// Valida el token guardado con /auth/me. Devuelve la sesión actualizada, null si es inválida (401),
// o lanza si no hay conexión (el caller decide si conserva la sesión local).
export async function validarSesion(sesion) {
  const response = await fetch(`${API_BASE}/auth/me`, { headers: { Authorization: `Bearer ${sesion.token}` } })
  if (response.status === 401) return null
  if (!response.ok) throw new Error(`Error: ${response.status}`)
  const me = await response.json()
  return normalizarSesion({ ...me, token: sesion.token })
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

// Descarga un archivo protegido: fetch con Bearer -> blob -> URL de objeto -> <a download>.
// El nombre sale de Content-Disposition (o `nombreDefecto`). Lanza Error con mensaje si falla.
export async function descargarArchivo(path, token, onSesionExpirada, nombreDefecto = 'archivo') {
  const response = await fetchConSesion(`${API_BASE}${path}`, {}, token, onSesionExpirada)
  if (!response.ok) throw new Error(await mensajeDeError(response, 'No se pudo descargar el archivo.'))
  const disposicion = response.headers.get('Content-Disposition') || ''
  const match = disposicion.match(/filename\*?=(?:UTF-8'')?"?([^";]+)"?/i)
  const nombre = match ? decodeURIComponent(match[1]) : nombreDefecto
  const blob = await response.blob()
  const url = URL.createObjectURL(blob)
  const enlace = document.createElement('a')
  enlace.href = url
  enlace.download = nombre
  document.body.appendChild(enlace)
  enlace.click()
  enlace.remove()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
  return nombre
}

// Cambia la contraseña de la sesión. Lanza Error con mensaje en español si falla.
export async function cambiarPassword(token, passwordActual, passwordNueva, onSesionExpirada) {
  const response = await fetchConSesion(
    `${API_BASE}/auth/cambiar-password`,
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ password_actual: passwordActual, password_nueva: passwordNueva }),
    },
    token,
    onSesionExpirada
  )
  if (!response.ok) throw new Error(await mensajeDeError(response, 'No se pudo cambiar la contraseña.'))
}

// Copia texto al portapapeles con respaldo para entornos sin HTTPS (LAN). Devuelve true si funcionó.
export async function copiarTexto(texto) {
  if (typeof navigator !== 'undefined' && navigator.clipboard?.writeText) {
    try {
      await navigator.clipboard.writeText(texto)
      return true
    } catch {
      // Fallback debajo si el navegador bloquea Clipboard API (ej. HTTP en red local).
    }
  }
  if (typeof document === 'undefined') return false
  try {
    const area = document.createElement('textarea')
    area.value = texto
    area.setAttribute('readonly', '')
    area.style.position = 'fixed'
    area.style.opacity = '0'
    area.style.pointerEvents = 'none'
    document.body.appendChild(area)
    area.select()
    const ok = document.execCommand('copy')
    area.remove()
    return ok
  } catch {
    return false
  }
}

// GET autenticado que devuelve JSON o lanza Error con el mensaje del backend.
export async function pedirJson(path, sesion, onSesionExpirada, porDefecto) {
  const response = await fetchConSesion(`${API_BASE}${path}`, {}, sesion.token, onSesionExpirada)
  if (!response.ok) throw new Error(await mensajeDeError(response, porDefecto))
  return response.json()
}

// Petición autenticada con cuerpo JSON (POST/PUT/PATCH/DELETE). Devuelve el JSON (o null si no hay cuerpo).
export async function enviarJson(method, path, body, sesion, onSesionExpirada, porDefecto) {
  const response = await fetchConSesion(
    `${API_BASE}${path}`,
    {
      method,
      headers: body === undefined ? {} : { 'Content-Type': 'application/json' },
      body: body === undefined ? undefined : JSON.stringify(body),
    },
    sesion.token,
    onSesionExpirada
  )
  if (!response.ok) throw new Error(await mensajeDeError(response, porDefecto))
  return response.json().catch(() => null)
}

// Token de reconexión del jugador en una partida (sessionStorage, por PIN).
export function obtenerJugadorToken(pin) {
  try {
    return sessionStorage.getItem(`jugadorToken:${pin}`)
  } catch {
    return null
  }
}

export function guardarJugadorToken(pin, token) {
  try {
    sessionStorage.setItem(`jugadorToken:${pin}`, token)
  } catch (error) {
    console.warn('No se pudo guardar el token de jugador:', error)
  }
}

// Formatos de fecha compartidos.
export function formatearFecha(iso) {
  if (!iso) return '--'
  const fecha = new Date(iso.endsWith('Z') || /[+-]\d\d:?\d\d$/.test(iso) ? iso : `${iso}Z`)
  return fecha.toLocaleString('es-EC', { dateStyle: 'short', timeStyle: 'short' })
}

import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import {
  BookOpen,
  Calendar,
  CalendarRange,
  Check,
  CheckCircle2,
  Cpu,
  Lock,
  Pencil,
  RotateCcw,
  RotateCw,
  Shield,
  Sparkles,
  Star,
  Trash2,
  X,
} from 'lucide-react'
import { API_BASE, enviarJson, fetchConSesion, formatearFecha, mensajeDeError, pedirJson } from '../api.js'
import { PROVEEDORES_IA, etiquetaRol, plural } from '../formatters.js'
import { DURATION, EASE, pulseElement, useStagger } from '../motion.js'
import Spinner from './Spinner.jsx'
import SubNav, { SubNavPanel } from './SubNav.jsx'
import IntegracionesPanel from './IntegracionesPanel.jsx'
import {
  Badge,
  Button,
  Card,
  Chip,
  EmptyState,
  Field,
  FormFooter,
  Input,
  Notice,
  PasswordInput,
  Select,
  Table,
  THead,
  Th,
  TBody,
  Tr,
  Td,
  Textarea,
  ToggleRow,
} from './ui'

const SECCIONES = [
  { id: 'docentes', label: 'Docentes' },
  { id: 'periodos', label: 'Períodos' },
  { id: 'llm', label: 'Inteligencia artificial' },
  { id: 'palabras', label: 'Palabras prohibidas' },
  { id: 'integraciones', label: 'Integraciones' },
]

const ROLES_STAFF = [
  {
    id: 'docente',
    label: 'Docente',
    icon: BookOpen,
    resumen: 'Gestiona sus cursos, nóminas, cuestionarios, partidas en vivo y diagnósticos pedagógicos.',
    permisos: [
      'Crear cursos y matricular estudiantes',
      'Diseñar cuestionarios y lanzar juegos en vivo',
      'Consultar diagnóstico por tema y estudiante',
    ],
  },
  {
    id: 'admin',
    label: 'Administrador',
    icon: Shield,
    resumen: 'Acceso total a la plataforma: cuentas del equipo, períodos académicos, IA y moderación.',
    permisos: [
      'Todos los permisos de gestión docente',
      'Administrar períodos académicos y cuentas',
      'Configurar motor IA, moderación e integraciones',
    ],
  },
]

const PRESETS_SYSTEM_PROMPT = [
  {
    id: 'estandar',
    label: 'Estándar pedagógico',
    esDefault: true,
  },
  {
    id: 'socratico',
    label: 'Tutor socrático',
    texto:
      'Eres un tutor académico socrático de una plataforma educativa gamificada. Responde siempre en español con cercanía y claridad. Antes de entregar la solución final a un estudiante, guía su razonamiento paso a paso mediante preguntas reflexivas breves y pistas progresivas; cuando hables con docentes o administradores, responde con análisis directo y sugerencias accionables. Apóyate estrictamente en los datos reales del contexto y nunca inventes notas, estudiantes ni métricas.',
  },
  {
    id: 'conciso',
    label: 'Conciso y práctico',
    texto:
      'Eres el asistente académico de una plataforma educativa gamificada. Responde siempre en español de forma breve, directa y estructurada en viñetas cortas. Incluye al menos un ejemplo concreto y un siguiente paso inmediato aplicable al rol del usuario (estudiante, docente o administrador). Usa únicamente los datos reales del contexto; si falta información, indícalo con honestidad sin inventar cifras ni registros.',
  },
  {
    id: 'nivelacion',
    label: 'Nivelación motivadora',
    texto:
      'Eres un tutor educativo cálido y motivador especializado en nivelación académica. Responde siempre en español con tono cercano, refuerzo positivo y analogías de la vida cotidiana para facilitar conceptos difíciles, dividiendo la explicación en pasos sencillos y alcanzables. Adapta tus orientaciones al rol del usuario (estudiante, docente o administrador) usando exclusivamente los datos reales del contexto sin inventar métricas ni resultados.',
  },
]

const MAX_SYSTEM_PROMPT = 4000

function inicialesDeUsuario(username) {
  const limpio = (username || '').trim()
  if (!limpio) return 'NU'
  const partes = limpio.split(/[._\-\s]+/).filter(Boolean)
  if (partes.length >= 2) {
    return `${partes[0][0]}${partes[1][0]}`.toUpperCase()
  }
  return limpio.slice(0, 2).toUpperCase()
}

function formatearFechaIso(iso) {
  if (!iso) return ''
  const match = String(iso).match(/^(\d{4})-(\d{2})-(\d{2})$/)
  if (!match) return iso
  const fecha = new Date(Number(match[1]), Number(match[2]) - 1, Number(match[3]))
  return fecha.toLocaleDateString('es-EC', { day: 'numeric', month: 'short', year: 'numeric' })
}

function rangoFechasTexto(inicio, fin) {
  const a = formatearFechaIso(inicio)
  const b = formatearFechaIso(fin)
  if (a && b) return `${a} → ${b}`
  if (a) return `Desde ${a}`
  if (b) return `Hasta ${b}`
  return 'Sin fechas definidas'
}

export default function AdminTab({ sesion, onSesionExpirada, onAbrirAsistente, onLlmConfigGuardada }) {
  const [seccionActiva, setSeccionActiva] = useState('docentes')

  // Docentes
  const [docentes, setDocentes] = useState(null)
  const [docentesError, setDocentesError] = useState('')
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [role, setRole] = useState('docente')
  const [creandoDocente, setCreandoDocente] = useState(false)
  const [crearMsg, setCrearMsg] = useState(null)
  const [confirmarDesactivarId, setConfirmarDesactivarId] = useState(null)
  const [cambiandoDocenteId, setCambiandoDocenteId] = useState(null)

  // IA / LLM
  const [llm, setLlm] = useState({ ai_provider: 'openai', ai_model: '', ai_base_url: '', ai_enabled: false })
  const [systemPrompt, setSystemPrompt] = useState('')
  const [systemPromptDefault, setSystemPromptDefault] = useState('')
  const [llmCargando, setLlmCargando] = useState(true)
  const [llmCargado, setLlmCargado] = useState(false)
  const [llmError, setLlmError] = useState('')
  const [llmKeys, setLlmKeys] = useState('--')
  const [apiKey, setApiKey] = useState('')
  const [guardandoLlm, setGuardandoLlm] = useState(false)
  const [llmMsg, setLlmMsg] = useState(null)
  const [estadoIa, setEstadoIa] = useState(null)

  // Palabras prohibidas
  const [palabras, setPalabras] = useState(null)
  const [palabrasError, setPalabrasError] = useState('')
  const [nuevaPalabra, setNuevaPalabra] = useState('')
  const [agregandoPalabra, setAgregandoPalabra] = useState(false)
  const [palabraMsg, setPalabraMsg] = useState(null)
  const [confirmarBorrarPalabraId, setConfirmarBorrarPalabraId] = useState(null)
  const [borrandoPalabraId, setBorrandoPalabraId] = useState(null)

  const cargarDocentes = useCallback(async () => {
    try {
      const response = await fetchConSesion(`${API_BASE}/admin/docentes`, {}, sesion.token, onSesionExpirada)
      if (!response.ok) throw new Error(await mensajeDeError(response, 'No se pudieron cargar las cuentas.'))
      const data = await response.json()
      setDocentes(data)
      setDocentesError('')
    } catch (error) {
      setDocentesError(error.message || 'No se pudieron cargar las cuentas.')
    }
  }, [sesion.token, onSesionExpirada])

  const cargarEstadoIa = useCallback(async () => {
    try {
      const response = await fetch(`${API_BASE}/sistema/ia`)
      if (response.ok) setEstadoIa(await response.json())
    } catch {
      // Estado informativo: si falla no bloquea el formulario.
    }
  }, [])

  const cargarConfigLlm = useCallback(async () => {
    setLlmCargando(true)
    setLlmError('')
    try {
      const response = await fetchConSesion(`${API_BASE}/admin/config/llm`, {}, sesion.token, onSesionExpirada)
      if (!response.ok) throw new Error(await mensajeDeError(response, 'No se pudo cargar la configuración de IA.'))
      const data = await response.json()
      setLlm({
        ai_provider: data.ai_provider || 'openai',
        ai_model: data.ai_model || '',
        ai_base_url: data.ai_base_url || '',
        ai_enabled: !!data.ai_enabled,
      })
      const promptDefault = data.ai_system_prompt_default || ''
      const promptCustom = (data.ai_system_prompt || '').trim()
      const promptEfectivo = data.ai_system_prompt_efectivo || promptCustom || promptDefault
      setSystemPromptDefault(promptDefault)
      setSystemPrompt(promptCustom || promptEfectivo)
      const keys = [
        data.openai_api_key ? `OpenAI: ${data.openai_api_key}` : null,
        data.anthropic_api_key ? `Anthropic: ${data.anthropic_api_key}` : null,
        data.gemini_api_key ? `Gemini: ${data.gemini_api_key}` : null,
        data.ai_api_key ? `Otro proveedor: ${data.ai_api_key}` : null,
      ].filter(Boolean)
      setLlmKeys(keys.length > 0 ? keys.join(' · ') : 'Ninguna configurada')
      setLlmCargado(true)
    } catch (error) {
      setLlmCargado(false)
      setLlmError(error.message || 'No se pudo cargar la configuración de IA.')
    } finally {
      setLlmCargando(false)
    }
  }, [sesion.token, onSesionExpirada])

  const cargarPalabras = useCallback(async () => {
    try {
      const response = await fetchConSesion(`${API_BASE}/admin/palabras-prohibidas`, {}, sesion.token, onSesionExpirada)
      if (!response.ok) throw new Error(await mensajeDeError(response, 'No se pudieron cargar las palabras prohibidas.'))
      setPalabras(await response.json())
      setPalabrasError('')
    } catch (error) {
      setPalabrasError(error.message || 'No se pudieron cargar las palabras prohibidas.')
    }
  }, [sesion.token, onSesionExpirada])

  useEffect(() => {
    cargarDocentes()
    cargarConfigLlm()
    cargarEstadoIa()
    cargarPalabras()
  }, [cargarDocentes, cargarConfigLlm, cargarEstadoIa, cargarPalabras])

  async function crearDocente(event) {
    event.preventDefault()
    if (!username.trim() || !password) {
      setCrearMsg({ texto: 'Usuario y contraseña son obligatorios.', ok: false })
      return
    }
    if (password.length < 6) {
      setCrearMsg({ texto: 'La contraseña debe tener al menos 6 caracteres.', ok: false })
      return
    }

    setCreandoDocente(true)
    setCrearMsg(null)
    try {
      const response = await fetchConSesion(
        `${API_BASE}/admin/docentes`,
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ username: username.trim(), password, role }),
        },
        sesion.token,
        onSesionExpirada
      )
      if (!response.ok) throw new Error(await mensajeDeError(response, 'No se pudo crear la cuenta.'))

      setCrearMsg({ texto: 'Cuenta creada correctamente.', ok: true })
      setUsername('')
      setPassword('')
      await cargarDocentes()
    } catch (error) {
      setCrearMsg({ texto: error.message, ok: false })
    } finally {
      setCreandoDocente(false)
    }
  }

  async function toggleActivo(id, nuevoEstado) {
    setCambiandoDocenteId(id)
    setDocentesError('')
    try {
      const response = await fetchConSesion(
        `${API_BASE}/admin/docentes/${id}`,
        {
          method: 'PATCH',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ activo: nuevoEstado }),
        },
        sesion.token,
        onSesionExpirada
      )
      if (!response.ok) throw new Error(await mensajeDeError(response, 'No se pudo actualizar la cuenta.'))
      setConfirmarDesactivarId(null)
      await cargarDocentes()
    } catch (error) {
      setDocentesError(error.message)
    } finally {
      setCambiandoDocenteId(null)
    }
  }

  const proveedorMeta = PROVEEDORES_IA.find((p) => p.value === llm.ai_provider) || PROVEEDORES_IA[0]

  async function guardarConfigLlm(event) {
    event.preventDefault()
    if (!llmCargado) return
    const necesitaUrl = !!proveedorMeta?.necesitaUrl
    const promptLimpio = systemPrompt.trim()
    const esPromptDefault = !promptLimpio || promptLimpio === systemPromptDefault.trim()
    const body = {
      ai_enabled: llm.ai_enabled,
      ai_provider: llm.ai_provider.trim() || null,
      ai_model: llm.ai_model.trim() || null,
      ai_base_url: necesitaUrl ? llm.ai_base_url.trim() : '',
      ai_system_prompt: esPromptDefault ? '' : promptLimpio,
    }
    if (apiKey.trim()) {
      body.api_key = apiKey.trim()
    }

    setGuardandoLlm(true)
    setLlmMsg(null)
    try {
      const response = await fetchConSesion(
        `${API_BASE}/admin/config/llm`,
        {
          method: 'PUT',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(body),
        },
        sesion.token,
        onSesionExpirada
      )
      if (!response.ok) throw new Error(await mensajeDeError(response, 'No se pudo guardar la configuración.'))

      setApiKey('')
      setLlmMsg({ texto: 'Configuración guardada correctamente.', ok: true })
      await Promise.all([cargarConfigLlm(), cargarEstadoIa()])
      onLlmConfigGuardada?.()
    } catch (error) {
      setLlmMsg({ texto: error.message, ok: false })
    } finally {
      setGuardandoLlm(false)
    }
  }

  async function agregarPalabra(event) {
    event.preventDefault()
    if (!nuevaPalabra.trim()) {
      setPalabraMsg({ texto: 'Escribe una palabra.', ok: false })
      return
    }
    setAgregandoPalabra(true)
    setPalabraMsg(null)
    try {
      const response = await fetchConSesion(
        `${API_BASE}/admin/palabras-prohibidas`,
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ palabra: nuevaPalabra.trim() }),
        },
        sesion.token,
        onSesionExpirada
      )
      if (!response.ok) throw new Error(await mensajeDeError(response, 'No se pudo agregar la palabra.'))
      setPalabraMsg({ texto: 'Palabra agregada.', ok: true })
      setNuevaPalabra('')
      await cargarPalabras()
    } catch (error) {
      setPalabraMsg({ texto: error.message, ok: false })
    } finally {
      setAgregandoPalabra(false)
    }
  }

  async function borrarPalabra(id) {
    setBorrandoPalabraId(id)
    setPalabraMsg(null)
    try {
      const response = await fetchConSesion(
        `${API_BASE}/admin/palabras-prohibidas/${id}`,
        { method: 'DELETE' },
        sesion.token,
        onSesionExpirada
      )
      if (!response.ok) throw new Error(await mensajeDeError(response, 'No se pudo eliminar la palabra.'))
      setConfirmarBorrarPalabraId(null)
      setPalabraMsg({ texto: 'Palabra eliminada.', ok: true })
      await cargarPalabras()
    } catch (error) {
      setPalabraMsg({ texto: error.message, ok: false })
    } finally {
      setBorrandoPalabraId(null)
    }
  }

  const etiquetaProveedorEstado =
    PROVEEDORES_IA.find((p) => p.value === estadoIa?.provider)?.label || estadoIa?.provider || '--'

  const rolSeleccionadoMeta = ROLES_STAFF.find((r) => r.id === role) || ROLES_STAFF[0]
  const passwordLista = password.length >= 6
  const usuarioLimpio = username.trim()
  const staffPreviewRef = useRef(null)
  const staffPreviewMountedRef = useRef(false)

  useEffect(() => {
    if (seccionActiva !== 'docentes' || !staffPreviewRef.current) return undefined
    if (!staffPreviewMountedRef.current) {
      staffPreviewMountedRef.current = true
      return undefined
    }
    const anim = pulseElement(staffPreviewRef.current, { scale: 1.012, duration: 240 })
    return () => {
      try {
        anim?.revert?.()
      } catch {
        // ignore
      }
    }
  }, [role, passwordLista, seccionActiva])

  const secciones = useMemo(
    () =>
      SECCIONES.map((s) => {
        if (s.id === 'docentes' && docentes) return { ...s, badge: docentes.length, badgeTone: 'neutral' }
        if (s.id === 'palabras' && palabras) return { ...s, badge: palabras.length, badgeTone: 'neutral' }
        return s
      }),
    [docentes, palabras]
  )

  return (
    <div className="flex flex-col gap-6">
      <SubNav secciones={secciones} activa={seccionActiva} onChange={setSeccionActiva} />

      <SubNavPanel key={seccionActiva}>
      {seccionActiva === 'docentes' && (
        <>
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
            <Card
              className="lg:col-span-7"
              title="Crear cuenta del equipo"
              description="Define el rol de acceso y las credenciales iniciales para un nuevo docente o administrador."
            >
              <form onSubmit={crearDocente} className="flex flex-col gap-6">
                <div className="flex flex-col gap-3">
                  <div className="flex items-center gap-2">
                    <span className="font-display text-xs font-semibold text-moss-700 bg-moss-50 border border-moss-200 rounded-md px-2 py-0.5 tnum">
                      01
                    </span>
                    <span className="text-xs font-semibold uppercase tracking-wide text-ink-muted">Rol y permisos</span>
                  </div>

                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                    {ROLES_STAFF.map((item) => {
                      const Icon = item.icon
                      const activo = role === item.id
                      return (
                        <button
                          key={item.id}
                          type="button"
                          onClick={() => setRole(item.id)}
                          disabled={creandoDocente}
                          aria-pressed={activo}
                          className={`text-left rounded-lg border p-4 transition-colors flex flex-col gap-2 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-moss-300 focus-visible:ring-offset-2 focus-visible:ring-offset-paper disabled:opacity-60 ${
                            activo
                              ? 'border-moss-500 bg-moss-50/70 ring-1 ring-moss-300/60'
                              : 'border-line-strong bg-surface hover:border-ink-faint hover:bg-paper/40'
                          }`}
                        >
                          <div className="flex items-center justify-between gap-2">
                            <span
                              className={`w-8 h-8 rounded-lg flex items-center justify-center ${
                                activo ? 'bg-moss-600 text-white' : 'bg-paper border border-line text-ink-muted'
                              }`}
                            >
                              <Icon size={16} />
                            </span>
                            {activo && <CheckCircle2 size={16} className="text-moss-600 shrink-0" />}
                          </div>
                          <div>
                            <p className="text-sm font-semibold text-ink">{item.label}</p>
                            <p className="text-xs text-ink-muted mt-1 leading-relaxed">{item.resumen}</p>
                          </div>
                        </button>
                      )
                    })}
                  </div>
                </div>

                <div className="flex flex-col gap-3">
                  <div className="flex items-center gap-2">
                    <span className="font-display text-xs font-semibold text-moss-700 bg-moss-50 border border-moss-200 rounded-md px-2 py-0.5 tnum">
                      02
                    </span>
                    <span className="text-xs font-semibold uppercase tracking-wide text-ink-muted">
                      Credenciales de acceso
                    </span>
                  </div>

                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                    <Field label="Usuario" help="Sin espacios. Se usará para iniciar sesión.">
                      <Input
                        type="text"
                        autoComplete="off"
                        placeholder="Ej. prof.garcia"
                        value={username}
                        onChange={(event) => setUsername(event.target.value)}
                        disabled={creandoDocente}
                      />
                    </Field>
                    <Field label="Contraseña" help="Mínimo 6 caracteres.">
                      <PasswordInput
                        autoComplete="new-password"
                        value={password}
                        onChange={(event) => setPassword(event.target.value)}
                        disabled={creandoDocente}
                      />
                    </Field>
                  </div>
                </div>

                {crearMsg && <Notice tone={crearMsg.ok ? 'success' : 'danger'}>{crearMsg.texto}</Notice>}

                <FormFooter>
                  <Button type="submit" disabled={creandoDocente}>
                    {creandoDocente ? 'Creando...' : 'Crear cuenta'}
                  </Button>
                </FormFooter>
              </form>
            </Card>

            <aside className="lg:col-span-5 lg:sticky lg:top-6">
              <div ref={staffPreviewRef} className="bg-surface border border-line rounded-lg overflow-hidden">
                <div className={`h-1 ${role === 'admin' ? 'bg-ochre' : 'bg-moss-400'}`} />
                <div className="bg-moss-900 text-paper px-6 py-5 flex flex-col gap-4">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-[11px] font-medium uppercase tracking-widest text-paper/70">
                      Credencial en vista previa
                    </span>
                    <span
                      className={`inline-flex items-center gap-1 rounded-md px-2 py-0.5 text-xs font-medium border ${
                        role === 'admin'
                          ? 'bg-ochre/20 text-ochre-50 border-ochre/40'
                          : 'bg-white/10 text-paper border-white/15'
                      }`}
                    >
                      {role === 'admin' ? <Shield size={12} /> : <BookOpen size={12} />}
                      {rolSeleccionadoMeta.label}
                    </span>
                  </div>

                  <div className="flex items-center gap-3.5">
                    <div className="w-12 h-12 rounded-xl bg-white/10 border border-white/15 flex items-center justify-center font-display text-lg font-medium text-paper shrink-0">
                      {inicialesDeUsuario(usuarioLimpio)}
                    </div>
                    <div className="min-w-0">
                      <p className="font-display text-xl font-medium text-paper truncate">
                        {usuarioLimpio || 'nuevo.usuario'}
                      </p>
                      <p className="text-xs text-paper/70 truncate">@{usuarioLimpio || 'usuario'}</p>
                    </div>
                  </div>
                </div>

                <div className="px-6 py-5 flex flex-col gap-4">
                  <div className="flex items-center justify-between gap-2 rounded-lg border border-line bg-paper/60 px-3.5 py-2.5 text-xs">
                    <span className="text-ink-muted">Estado de contraseña</span>
                    {passwordLista ? (
                      <span className="inline-flex items-center gap-1 font-medium text-moss-700">
                        <CheckCircle2 size={13} />
                        Lista ({password.length} caracteres)
                      </span>
                    ) : (
                      <span className="text-ink-faint tnum">
                        {password.length === 0 ? 'Pendiente' : `Faltan ${6 - password.length} caracteres`}
                      </span>
                    )}
                  </div>

                  <div className="flex flex-col gap-2">
                    <p className="text-xs font-semibold uppercase tracking-wide text-ink-muted">
                      Capacidades al iniciar sesión
                    </p>
                    <ul className="flex flex-col gap-2 text-xs text-ink">
                      {rolSeleccionadoMeta.permisos.map((permiso) => (
                        <li key={permiso} className="flex items-start gap-2">
                          <Check size={14} className="text-moss-600 shrink-0 mt-0.5" />
                          <span>{permiso}</span>
                        </li>
                      ))}
                    </ul>
                  </div>
                </div>
              </div>
            </aside>
          </div>

          <Card title="Cuentas existentes">
            {docentesError && <Notice tone="danger">{docentesError}</Notice>}
            {!docentes && !docentesError && <Spinner label="Cargando cuentas..." />}
            {docentes && docentes.length === 0 && <EmptyState>No hay cuentas creadas todavía.</EmptyState>}
            {docentes && docentes.length > 0 && (
              <Table>
                <THead>
                  <Th>Usuario</Th>
                  <Th>Rol</Th>
                  <Th>Estado</Th>
                  <Th>Creada</Th>
                  <Th />
                </THead>
                <TBody>
                  {docentes.map((d) => {
                    const esMiCuenta = d.username === sesion.username
                    const ocupado = cambiandoDocenteId === d.id
                    return (
                      <Tr key={d.id}>
                        <Td>
                          <span className="font-medium">@{d.username}</span>
                          {esMiCuenta && (
                            <Badge tone="moss" className="ml-2">
                              Tu cuenta
                            </Badge>
                          )}
                        </Td>
                        <Td>
                          <Badge tone={d.role === 'admin' ? 'clay' : 'neutral'}>{etiquetaRol(d.role)}</Badge>
                        </Td>
                        <Td>
                          <span className="inline-flex items-center gap-1.5">
                            {d.activo ? <Check size={14} className="text-moss-600" /> : <X size={14} className="text-danger" />}
                            {d.activo ? 'Activo' : 'Inactivo'}
                          </span>
                        </Td>
                        <Td numeric>{formatearFecha(d.creado_en)}</Td>
                        <Td align="right">
                          {d.activo ? (
                            esMiCuenta ? (
                              <Button variant="secondary" size="sm" disabled title="No puedes desactivar tu propia cuenta">
                                Desactivar
                              </Button>
                            ) : confirmarDesactivarId === d.id ? (
                              <span className="inline-flex flex-wrap items-center justify-end gap-2">
                                <span className="text-xs text-ink-muted">¿Desactivar cuenta?</span>
                                <Button
                                  variant="danger"
                                  size="sm"
                                  disabled={ocupado}
                                  onClick={() => toggleActivo(d.id, false)}
                                >
                                  {ocupado ? 'Desactivando...' : 'Sí, desactivar'}
                                </Button>
                                <Button
                                  variant="secondary"
                                  size="sm"
                                  disabled={ocupado}
                                  onClick={() => setConfirmarDesactivarId(null)}
                                >
                                  Cancelar
                                </Button>
                              </span>
                            ) : (
                              <Button
                                variant="secondary"
                                size="sm"
                                disabled={ocupado}
                                onClick={() => setConfirmarDesactivarId(d.id)}
                              >
                                Desactivar
                              </Button>
                            )
                          ) : (
                            <Button
                              variant="secondary"
                              size="sm"
                              disabled={ocupado}
                              onClick={() => toggleActivo(d.id, true)}
                            >
                              {ocupado ? 'Activando...' : 'Activar'}
                            </Button>
                          )}
                        </Td>
                      </Tr>
                    )
                  })}
                </TBody>
              </Table>
            )}
          </Card>
        </>
      )}

      {seccionActiva === 'periodos' && <SeccionPeriodos sesion={sesion} onSesionExpirada={onSesionExpirada} />}

      {seccionActiva === 'llm' && (
        <div className="flex flex-col gap-6">
          {estadoIa && (
            <Notice
              tone={estadoIa.modo_actual === 'ia' ? 'success' : 'info'}
              icon={estadoIa.modo_actual === 'ia' ? Sparkles : Cpu}
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <span className="font-medium">
                    {estadoIa.modo_actual === 'ia' ? 'Operando con IA' : 'Modo reglas locales'}
                  </span>
                  <span className="text-xs text-ink-muted ml-2">
                    Proveedor: {etiquetaProveedorEstado}
                    {estadoIa.model ? ` · Modelo: ${estadoIa.model}` : ''}
                  </span>
                </div>
                <div className="flex flex-wrap items-center gap-1.5">
                  <Badge tone={estadoIa.modo_actual === 'ia' ? 'moss' : 'neutral'}>
                    {estadoIa.modo_actual === 'ia' ? 'IA activa' : 'Reglas locales'}
                  </Badge>
                  {estadoIa.ai_system_prompt_custom_activo && (
                    <Badge tone="moss">Prompt personalizado</Badge>
                  )}
                </div>
              </div>
            </Notice>
          )}

          <Card
            className="max-w-3xl"
            title="Motor de retroalimentación y chat"
            description="Configura el proveedor de inteligencia artificial y las instrucciones base del sistema. Si se desactiva o no hay clave configurada, el sistema opera con el motor pedagógico por reglas."
          >
            {llmCargando && !llmCargado && <Spinner label="Cargando configuración..." />}

            {llmError && (
              <Notice tone="danger">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <span>{llmError}</span>
                  <Button variant="secondary" size="sm" onClick={cargarConfigLlm} disabled={llmCargando}>
                    <RotateCw size={13} />
                    Reintentar
                  </Button>
                </div>
              </Notice>
            )}

            {llmCargado && (
              <form onSubmit={guardarConfigLlm} className="flex flex-col gap-5">
                <ToggleRow
                  label="Activar respuestas con IA"
                  help="Usa el modelo configurado para enriquecer el chat y la retroalimentación de intentos."
                  checked={llm.ai_enabled}
                  onChange={(checked) => setLlm((prev) => ({ ...prev, ai_enabled: checked }))}
                  disabled={guardandoLlm}
                />

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                  <Field label="Proveedor de IA">
                    <Select
                      value={llm.ai_provider}
                      onChange={(event) => {
                        const nuevo = event.target.value
                        const meta = PROVEEDORES_IA.find((p) => p.value === nuevo)
                        setLlm((prev) => ({
                          ...prev,
                          ai_provider: nuevo,
                          ai_base_url: meta?.necesitaUrl ? prev.ai_base_url : '',
                        }))
                      }}
                      disabled={guardandoLlm}
                    >
                      {PROVEEDORES_IA.map((p) => (
                        <option key={p.value} value={p.value}>
                          {p.label}
                        </option>
                      ))}
                      {llm.ai_provider && !PROVEEDORES_IA.some((p) => p.value === llm.ai_provider) && (
                        <option value={llm.ai_provider}>{llm.ai_provider}</option>
                      )}
                    </Select>
                  </Field>

                  <Field label="Modelo">
                    <Input
                      type="text"
                      value={llm.ai_model}
                      onChange={(event) => setLlm({ ...llm, ai_model: event.target.value })}
                      placeholder={proveedorMeta?.modeloPlaceholder || 'Nombre del modelo'}
                      disabled={guardandoLlm}
                    />
                  </Field>

                  {proveedorMeta?.necesitaUrl && (
                    <Field
                      label="URL del servidor"
                      help="Déjala vacía para usar el valor predeterminado."
                      className={llm.ai_provider === 'local_ollama' ? 'sm:col-span-2' : ''}
                    >
                      <Input
                        type="text"
                        value={llm.ai_base_url}
                        onChange={(event) => setLlm({ ...llm, ai_base_url: event.target.value })}
                        placeholder={proveedorMeta.urlPlaceholder}
                        disabled={guardandoLlm}
                      />
                    </Field>
                  )}

                  {llm.ai_provider !== 'local_ollama' && (
                    <Field
                      label="Nueva clave de API (opcional)"
                      help="Déjala vacía para conservar la clave actual."
                      className={!proveedorMeta?.necesitaUrl ? 'sm:col-span-2' : ''}
                    >
                      <PasswordInput
                        autoComplete="off"
                        value={apiKey}
                        onChange={(event) => setApiKey(event.target.value)}
                        placeholder="Ingresar solo si deseas reemplazarla"
                        disabled={guardandoLlm}
                      />
                    </Field>
                  )}
                </div>

                <div className="rounded-lg border border-line bg-paper/50 px-4 py-3 flex flex-col gap-1">
                  <span className="text-xs font-medium text-ink-muted uppercase tracking-wide">
                    Claves guardadas (enmascaradas)
                  </span>
                  <p className="text-xs text-ink break-words">{llmKeys}</p>
                </div>

                {/* Estudio de Prompt base del sistema */}
                {(() => {
                  const promptLimpio = systemPrompt.trim()
                  const defaultLimpio = systemPromptDefault.trim()
                  const esPersonalizado = Boolean(promptLimpio && promptLimpio !== defaultLimpio)

                  return (
                    <section className="rounded-lg border border-line bg-paper/45 p-4 flex flex-col gap-3.5">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex flex-wrap items-center gap-2">
                          <h3 className="text-sm font-semibold text-ink">Prompt base del sistema</h3>
                          <Badge tone={esPersonalizado ? 'moss' : 'neutral'}>
                            {esPersonalizado ? 'Personalizado' : 'Por defecto'}
                          </Badge>
                        </div>

                        <Button
                          variant="ghost"
                          size="sm"
                          disabled={guardandoLlm || promptLimpio === defaultLimpio}
                          onClick={() => setSystemPrompt(systemPromptDefault)}
                        >
                          <RotateCcw size={13} />
                          Restaurar por defecto
                        </Button>
                      </div>

                      <div className="flex flex-col gap-1.5">
                        <span className="text-xs font-medium text-ink-muted">Perfiles pedagógicos rápidos</span>
                        <div className="flex flex-wrap gap-1.5">
                          {PRESETS_SYSTEM_PROMPT.map((preset) => {
                            const textoPreset = preset.esDefault ? systemPromptDefault : preset.texto
                            const activo = promptLimpio === (textoPreset || '').trim()
                            return (
                              <Chip
                                key={preset.id}
                                active={activo}
                                disabled={guardandoLlm}
                                onClick={() => setSystemPrompt(textoPreset || '')}
                              >
                                {preset.label}
                              </Chip>
                            )
                          })}
                        </div>
                      </div>

                      <Field
                        label="Instrucciones del sistema"
                        help="Se envía como instrucción de sistema en cada solicitud de retroalimentación y del asistente educativo. El formato JSON obligatorio se preserva automáticamente."
                      >
                        <Textarea
                          rows={6}
                          maxLength={MAX_SYSTEM_PROMPT}
                          value={systemPrompt}
                          onChange={(event) => setSystemPrompt(event.target.value)}
                          placeholder="Define el rol, tono pedagógico y reglas de respuesta del asistente..."
                          disabled={guardandoLlm}
                        />
                      </Field>

                      <div className="flex items-center justify-between gap-2 text-xs text-ink-muted">
                        <span>
                          {promptLimpio === defaultLimpio || !promptLimpio
                            ? 'Se usará el prompt predeterminado de la plataforma.'
                            : 'Se guardará como instrucción personalizada en la base de datos.'}
                        </span>
                        <span className="tnum font-medium shrink-0">
                          {systemPrompt.length} / {MAX_SYSTEM_PROMPT}
                        </span>
                      </div>
                    </section>
                  )
                })()}

                {llmMsg && <Notice tone={llmMsg.ok ? 'success' : 'danger'}>{llmMsg.texto}</Notice>}

                <FormFooter>
                  {onAbrirAsistente && (
                    <Button variant="secondary" onClick={onAbrirAsistente} disabled={guardandoLlm}>
                      <Sparkles size={14} className="text-ochre-600" />
                      Probar en el asistente
                    </Button>
                  )}
                  <Button type="submit" disabled={guardandoLlm || !llmCargado}>
                    {guardandoLlm ? 'Guardando...' : 'Guardar configuración'}
                  </Button>
                </FormFooter>
              </form>
            )}
          </Card>
        </div>
      )}

      {seccionActiva === 'integraciones' && <IntegracionesPanel sesion={sesion} onSesionExpirada={onSesionExpirada} />}

      {seccionActiva === 'palabras' && (
        <>
          <Card
            className="max-w-2xl"
            title="Agregar palabra prohibida"
            description="Los apodos del juego en vivo que contengan estas palabras se rechazan (no distingue mayúsculas)."
          >
            <form onSubmit={agregarPalabra} className="flex flex-col gap-4">
              <Field label="Palabra">
                <Input
                  type="text"
                  placeholder="Escribe el término a bloquear..."
                  value={nuevaPalabra}
                  onChange={(event) => setNuevaPalabra(event.target.value)}
                  disabled={agregandoPalabra}
                />
              </Field>
              {palabraMsg && <Notice tone={palabraMsg.ok ? 'success' : 'danger'}>{palabraMsg.texto}</Notice>}
              <FormFooter>
                <Button type="submit" disabled={agregandoPalabra}>
                  {agregandoPalabra ? 'Agregando...' : 'Agregar palabra'}
                </Button>
              </FormFooter>
            </form>
          </Card>

          <Card title="Palabras prohibidas">
            {palabrasError && <Notice tone="danger">{palabrasError}</Notice>}
            {!palabras && !palabrasError && <Spinner label="Cargando palabras..." />}
            {palabras && palabras.length === 0 && <EmptyState>No hay palabras prohibidas todavía.</EmptyState>}
            {palabras && palabras.length > 0 && (
              <Table>
                <THead>
                  <Th>Palabra</Th>
                  <Th>Agregada por</Th>
                  <Th>Fecha</Th>
                  <Th />
                </THead>
                <TBody>
                  {palabras.map((p) => {
                    const ocupado = borrandoPalabraId === p.id
                    return (
                      <Tr key={p.id}>
                        <Td className="font-medium">{p.palabra}</Td>
                        <Td>{p.creado_por || '--'}</Td>
                        <Td numeric>{formatearFecha(p.creado_en)}</Td>
                        <Td align="right">
                          {confirmarBorrarPalabraId === p.id ? (
                            <span className="inline-flex flex-wrap items-center justify-end gap-2">
                              <span className="text-xs text-ink-muted">¿Eliminar?</span>
                              <Button
                                variant="danger"
                                size="sm"
                                disabled={ocupado}
                                onClick={() => borrarPalabra(p.id)}
                              >
                                {ocupado ? 'Eliminando...' : 'Sí, eliminar'}
                              </Button>
                              <Button
                                variant="secondary"
                                size="sm"
                                disabled={ocupado}
                                onClick={() => setConfirmarBorrarPalabraId(null)}
                              >
                                Cancelar
                              </Button>
                            </span>
                          ) : (
                            <Button
                              variant="ghost"
                              size="sm"
                              disabled={ocupado}
                              onClick={() => setConfirmarBorrarPalabraId(p.id)}
                            >
                              <Trash2 size={13} />
                              Eliminar
                            </Button>
                          )}
                        </Td>
                      </Tr>
                    )
                  })}
                </TBody>
              </Table>
            )}
          </Card>
        </>
      )}
      </SubNavPanel>
    </div>
  )
}

function SeccionPeriodos({ sesion, onSesionExpirada }) {
  const [periodos, setPeriodos] = useState(null)
  const [errorLista, setErrorLista] = useState('')
  const [editando, setEditando] = useState(null) // objeto periodo o null
  const [nombre, setNombre] = useState('')
  const [fechaInicio, setFechaInicio] = useState('')
  const [fechaFin, setFechaFin] = useState('')
  const [esVigente, setEsVigente] = useState(false)
  const [guardando, setGuardando] = useState(false)
  const [formMsg, setFormMsg] = useState(null)
  const [confirmarCerrarId, setConfirmarCerrarId] = useState(null)
  const [ocupadoId, setOcupadoId] = useState(null)
  const formRef = useRef(null)
  const periodoPreviewRef = useRef(null)
  const periodoPreviewMountedRef = useRef(false)
  const periodosListRef = useRef(null)

  useEffect(() => {
    if (!periodoPreviewRef.current) return undefined
    if (!periodoPreviewMountedRef.current) {
      periodoPreviewMountedRef.current = true
      return undefined
    }
    const anim = pulseElement(periodoPreviewRef.current, { scale: 1.012, duration: 240 })
    return () => {
      try {
        anim?.revert?.()
      } catch {
        // ignore
      }
    }
  }, [esVigente, fechaInicio, fechaFin, editando?.id])

  useStagger(
    periodosListRef,
    '[data-periodo-card]',
    { y: 10, step: 45, duration: DURATION.normal, ease: EASE.out, enabled: Boolean(periodos?.length) },
    [periodos?.length]
  )

  const presetsCiclo = useMemo(() => {
    const anio = new Date().getFullYear()
    return [`${anio}-1`, `${anio}-2`, `${anio + 1}-1`, `${anio + 1}-2`]
  }, [])

  const cargar = useCallback(async () => {
    try {
      const data = await pedirJson('/admin/periodos', sesion, onSesionExpirada, 'No se pudieron cargar los períodos académicos.')
      setPeriodos(data.periodos || [])
      setErrorLista('')
    } catch (err) {
      setErrorLista(err.message || 'No se pudieron cargar los períodos académicos.')
    }
  }, [sesion, onSesionExpirada])

  useEffect(() => {
    cargar()
  }, [cargar])

  function limpiarFormulario() {
    setEditando(null)
    setNombre('')
    setFechaInicio('')
    setFechaFin('')
    setEsVigente(false)
    setFormMsg(null)
  }

  function empezarEdicion(p) {
    setEditando(p)
    setNombre(p.nombre || '')
    setFechaInicio(p.fecha_inicio || '')
    setFechaFin(p.fecha_fin || '')
    setEsVigente(Boolean(p.es_vigente))
    setFormMsg(null)
    setConfirmarCerrarId(null)
    formRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' })
  }

  async function guardarPeriodo(event) {
    event.preventDefault()
    if (!nombre.trim()) {
      setFormMsg({ texto: 'Ingresa el nombre del período académico.', ok: false })
      return
    }
    if (fechaInicio && fechaFin && fechaFin < fechaInicio) {
      setFormMsg({ texto: 'La fecha de fin no puede ser anterior a la fecha de inicio.', ok: false })
      return
    }

    setGuardando(true)
    setFormMsg(null)
    try {
      const body = {
        nombre: nombre.trim(),
        fecha_inicio: fechaInicio || null,
        fecha_fin: fechaFin || null,
        es_vigente: editando && !editando.activo ? false : esVigente,
      }
      if (editando) {
        await enviarJson('PUT', `/admin/periodos/${editando.id}`, body, sesion, onSesionExpirada, 'No se pudo actualizar el período.')
        setFormMsg({ texto: `Período «${body.nombre}» actualizado.`, ok: true })
        setEditando(null)
      } else {
        await enviarJson('POST', '/admin/periodos', body, sesion, onSesionExpirada, 'No se pudo crear el período.')
        setFormMsg({ texto: `Período «${body.nombre}» creado correctamente.`, ok: true })
      }
      setNombre('')
      setFechaInicio('')
      setFechaFin('')
      setEsVigente(false)
      await cargar()
    } catch (err) {
      setFormMsg({ texto: err.message, ok: false })
    } finally {
      setGuardando(false)
    }
  }

  async function accionPeriodo(id, sufijo, mensajeFallback) {
    setOcupadoId(id)
    setErrorLista('')
    try {
      await enviarJson('POST', `/admin/periodos/${id}/${sufijo}`, undefined, sesion, onSesionExpirada, mensajeFallback)
      setConfirmarCerrarId(null)
      if (editando?.id === id) {
        limpiarFormulario()
      } else if (sufijo === 'vigente' && editando) {
        setEsVigente(false)
      }
      await cargar()
    } catch (err) {
      setErrorLista(err.message)
    } finally {
      setOcupadoId(null)
    }
  }

  const editandoCerrado = Boolean(editando && !editando.activo)
  const estadoPreview = editandoCerrado ? 'Cerrado' : esVigente ? 'Período vigente' : 'Activo'
  const ejemploPreset = presetsCiclo[1] || '2026-2'

  return (
    <div className="flex flex-col gap-6">
      <div ref={formRef} className="scroll-mt-6 grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
        <Card
          className="lg:col-span-7"
          title={editando ? `Editar período · ${editando.nombre}` : 'Nuevo período académico'}
          description={
            editando
              ? 'Al cambiar el nombre se actualizará automáticamente en todos los cursos vinculados.'
              : 'Organiza los cursos y reportes por ciclo lectivo. El período vigente se preselecciona al crear cursos.'
          }
          actions={editando ? <Badge tone="warning">Editando</Badge> : null}
        >
          <form onSubmit={guardarPeriodo} noValidate className="flex flex-col gap-6">
            <div className="flex flex-col gap-3">
              <div className="flex items-center gap-2">
                <span className="font-display text-xs font-semibold text-moss-700 bg-moss-50 border border-moss-200 rounded-md px-2 py-0.5 tnum">
                  01
                </span>
                <span className="text-xs font-semibold uppercase tracking-wide text-ink-muted">Ciclo lectivo</span>
              </div>

              <Field label="Nombre del período" help="Máximo 40 caracteres. Ej. 2026-1, 2026-2 o Verano 2026.">
                <Input
                  type="text"
                  maxLength={40}
                  value={nombre}
                  onChange={(e) => setNombre(e.target.value)}
                  placeholder={`Ej. ${ejemploPreset}`}
                  disabled={guardando}
                />
              </Field>

              <div className="flex flex-wrap items-center gap-1.5">
                <span className="text-xs text-ink-faint mr-1">Sugerencias:</span>
                {presetsCiclo.map((preset) => {
                  const activo = nombre.trim() === preset
                  return (
                    <button
                      key={preset}
                      type="button"
                      onClick={() => setNombre(preset)}
                      disabled={guardando}
                      className={`rounded-md border px-2.5 py-1 text-xs font-medium tnum transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-moss-300 ${
                        activo
                          ? 'bg-moss-500 text-white border-moss-500'
                          : 'bg-paper text-ink-muted border-line-strong hover:border-moss-400 hover:text-moss-700'
                      }`}
                    >
                      {preset}
                    </button>
                  )
                })}
              </div>
            </div>

            <div className="flex flex-col gap-3">
              <div className="flex items-center gap-2">
                <span className="font-display text-xs font-semibold text-moss-700 bg-moss-50 border border-moss-200 rounded-md px-2 py-0.5 tnum">
                  02
                </span>
                <span className="text-xs font-semibold uppercase tracking-wide text-ink-muted">Fechas y vigencia</span>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <Field label="Fecha inicio (opcional)">
                  <Input
                    type="date"
                    value={fechaInicio}
                    onChange={(e) => setFechaInicio(e.target.value)}
                    disabled={guardando}
                  />
                </Field>
                <Field label="Fecha fin (opcional)">
                  <Input
                    type="date"
                    value={fechaFin}
                    onChange={(e) => setFechaFin(e.target.value)}
                    disabled={guardando}
                  />
                </Field>
              </div>

              <ToggleRow
                label="Marcar como período vigente"
                help={
                  editandoCerrado
                    ? 'Este período está cerrado. Reábrelo desde el listado para poder marcarlo como vigente.'
                    : 'Solo existe un período vigente a la vez; los nuevos cursos lo tomarán por defecto.'
                }
                checked={!editandoCerrado && esVigente}
                onChange={setEsVigente}
                disabled={guardando || editandoCerrado}
              />
            </div>

            {formMsg && <Notice tone={formMsg.ok ? 'success' : 'danger'}>{formMsg.texto}</Notice>}

            <FormFooter>
              {editando && (
                <Button variant="secondary" onClick={limpiarFormulario} disabled={guardando}>
                  Cancelar edición
                </Button>
              )}
              <Button type="submit" disabled={guardando}>
                {guardando ? 'Guardando...' : editando ? 'Guardar cambios' : 'Crear período'}
              </Button>
            </FormFooter>
          </form>
        </Card>

        <aside className="lg:col-span-5 lg:sticky lg:top-6">
          <div ref={periodoPreviewRef} className="bg-surface border border-line rounded-lg overflow-hidden">
            <div className="h-1 bg-ochre" />
            <div className="bg-moss-900 text-paper px-6 py-5 flex flex-col gap-4">
              <div className="flex items-center justify-between gap-2">
                <span className="inline-flex items-center gap-1.5 text-[11px] font-medium uppercase tracking-widest text-paper/70">
                  <CalendarRange size={13} className="text-ochre" />
                  Ciclo académico
                </span>
                <span
                  className={`inline-flex items-center gap-1 rounded-md border px-2 py-0.5 text-xs font-medium ${
                    editandoCerrado
                      ? 'bg-white/10 text-paper/80 border-white/15'
                      : esVigente
                        ? 'bg-ochre/20 text-ochre-50 border-ochre/50'
                        : 'bg-moss-800 text-moss-200 border-moss-700'
                  }`}
                >
                  {esVigente && !editandoCerrado && <Star size={11} />}
                  {estadoPreview}
                </span>
              </div>

              <div>
                <p className="font-display text-2xl sm:text-3xl font-medium text-paper leading-tight break-words">
                  {nombre.trim() || `Ej. ${ejemploPreset}`}
                </p>
                <p className="mt-2 inline-flex items-center gap-1.5 text-xs text-paper/80 tnum">
                  <Calendar size={13} className="text-ochre shrink-0" />
                  {rangoFechasTexto(fechaInicio, fechaFin)}
                </p>
              </div>
            </div>

            <div className="px-6 py-5 flex flex-col gap-3">
              <p className="text-xs font-semibold uppercase tracking-wide text-ink-muted">Cómo impacta en la plataforma</p>
              <p className="text-xs text-ink leading-relaxed">
                Los períodos activos agrupan cursos y paralelos de cada ciclo lectivo, permiten filtrar cohortes en el
                listado de cursos y mantienen separada la analítica histórica al cerrar un semestre.
              </p>
              <div className="rounded-lg border border-line bg-paper/60 px-3.5 py-2.5 text-xs text-ink-muted flex items-center justify-between gap-2">
                <span>Ventana lectiva</span>
                <span className="font-medium text-ink tnum">{rangoFechasTexto(fechaInicio, fechaFin)}</span>
              </div>
            </div>
          </div>
        </aside>
      </div>

      <Card
        title={periodos ? `Períodos registrados (${periodos.length})` : 'Períodos registrados'}
        description="Los períodos cerrados conservan sus cursos e historial pero dejan de ofrecerse para crear cursos nuevos."
      >
        {errorLista && <Notice tone="danger">{errorLista}</Notice>}
        {!periodos && !errorLista && <Spinner label="Cargando períodos..." />}
        {periodos && periodos.length === 0 && (
          <EmptyState title="No hay períodos académicos">Crea el primer ciclo arriba para empezar a organizar tus cursos.</EmptyState>
        )}
        {periodos && periodos.length > 0 && (
          <div ref={periodosListRef} className="flex flex-col gap-3">
            {periodos.map((p) => {
              const ocupado = ocupadoId === p.id
              const esEditando = editando?.id === p.id
              return (
                <div
                  key={p.id}
                  data-periodo-card=""
                  className={`rounded-lg border px-5 py-4 flex flex-col sm:flex-row sm:items-center justify-between gap-4 transition-colors ${
                    esEditando
                      ? 'border-ochre/60 bg-ochre-50/50'
                      : p.es_vigente
                        ? 'border-moss-300 bg-moss-50/40'
                        : p.activo
                          ? 'border-line bg-surface'
                          : 'border-line bg-paper/60'
                  }`}
                >
                  <div className="flex flex-col gap-1.5 min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-display text-lg font-medium text-ink">{p.nombre}</span>
                      {p.es_vigente && (
                        <Badge tone="moss">
                          <Star size={11} />
                          Vigente
                        </Badge>
                      )}
                      <Badge tone={p.activo ? 'moss' : 'neutral'}>
                        {p.activo ? 'Activo' : 'Cerrado'}
                      </Badge>
                    </div>
                    <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-ink-muted tnum">
                      <span className="inline-flex items-center gap-1.5">
                        <Calendar size={13} className="text-ink-faint" />
                        {rangoFechasTexto(p.fecha_inicio, p.fecha_fin)}
                      </span>
                      <span>{plural(p.cursos, 'curso', 'cursos')}</span>
                    </div>
                  </div>

                  <div className="flex flex-wrap items-center gap-2 shrink-0">
                    {confirmarCerrarId === p.id ? (
                      <span className="inline-flex flex-wrap items-center gap-2">
                        <span className="text-xs text-ink-muted">¿Cerrar este período?</span>
                        <Button
                          variant="danger"
                          size="sm"
                          disabled={ocupado}
                          onClick={() => accionPeriodo(p.id, 'cerrar', 'No se pudo cerrar el período.')}
                        >
                          {ocupado ? 'Cerrando...' : 'Sí, cerrar'}
                        </Button>
                        <Button
                          variant="secondary"
                          size="sm"
                          disabled={ocupado}
                          onClick={() => setConfirmarCerrarId(null)}
                        >
                          Cancelar
                        </Button>
                      </span>
                    ) : (
                      <>
                        {p.activo && !p.es_vigente && (
                          <Button
                            variant="secondary"
                            size="sm"
                            disabled={ocupado}
                            onClick={() => accionPeriodo(p.id, 'vigente', 'No se pudo marcar como vigente.')}
                          >
                            <Star size={13} />
                            {ocupado ? 'Actualizando...' : 'Marcar vigente'}
                          </Button>
                        )}
                        <Button variant="ghost" size="sm" disabled={ocupado} onClick={() => empezarEdicion(p)}>
                          <Pencil size={13} />
                          Editar
                        </Button>
                        {p.activo ? (
                          <Button
                            variant="ghost"
                            size="sm"
                            disabled={ocupado}
                            onClick={() => setConfirmarCerrarId(p.id)}
                          >
                            <Lock size={13} />
                            Cerrar
                          </Button>
                        ) : (
                          <Button
                            variant="secondary"
                            size="sm"
                            disabled={ocupado}
                            onClick={() => accionPeriodo(p.id, 'reabrir', 'No se pudo reabrir el período.')}
                          >
                            <RotateCcw size={13} />
                            {ocupado ? 'Reabriendo...' : 'Reabrir'}
                          </Button>
                        )}
                      </>
                    )}
                  </div>
                </div>
              )
            })}
          </div>
        )}
      </Card>
    </div>
  )
}

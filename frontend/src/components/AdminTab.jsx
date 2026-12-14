import { useCallback, useEffect, useState } from 'react'
import { Check, Cpu, RotateCw, Sparkles, Trash2, X } from 'lucide-react'
import { API_BASE, fetchConSesion, formatearFecha, mensajeDeError } from '../api.js'
import { PROVEEDORES_IA, etiquetaRol } from '../formatters.js'
import Spinner from './Spinner.jsx'
import SubNav from './SubNav.jsx'
import IntegracionesPanel from './IntegracionesPanel.jsx'
import {
  Badge,
  Button,
  Card,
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
  ToggleRow,
} from './ui'

const SECCIONES = [
  { id: 'docentes', label: 'Docentes' },
  { id: 'llm', label: 'Inteligencia artificial' },
  { id: 'palabras', label: 'Palabras prohibidas' },
  { id: 'integraciones', label: 'Integraciones' },
]

export default function AdminTab({ sesion, onSesionExpirada }) {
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
    const body = {
      ai_enabled: llm.ai_enabled,
      ai_provider: llm.ai_provider.trim() || null,
      ai_model: llm.ai_model.trim() || null,
      ai_base_url: necesitaUrl ? llm.ai_base_url.trim() : '',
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

  return (
    <div className="flex flex-col gap-6">
      <SubNav secciones={SECCIONES} activa={seccionActiva} onChange={setSeccionActiva} />

      {seccionActiva === 'docentes' && (
        <>
          <Card title="Crear docente o administrador" className="max-w-2xl">
            <form onSubmit={crearDocente} className="flex flex-col gap-5">
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <Field label="Usuario" className="sm:col-span-2">
                  <Input
                    type="text"
                    autoComplete="off"
                    placeholder="Ej. prof.garcia"
                    value={username}
                    onChange={(event) => setUsername(event.target.value)}
                    disabled={creandoDocente}
                  />
                </Field>
                <Field label="Rol">
                  <Select value={role} onChange={(event) => setRole(event.target.value)} disabled={creandoDocente}>
                    <option value="docente">Docente</option>
                    <option value="admin">Administrador</option>
                  </Select>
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
              {crearMsg && <Notice tone={crearMsg.ok ? 'success' : 'danger'}>{crearMsg.texto}</Notice>}
              <FormFooter>
                <Button type="submit" disabled={creandoDocente}>
                  {creandoDocente ? 'Creando...' : 'Crear cuenta'}
                </Button>
              </FormFooter>
            </form>
          </Card>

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
                <Badge tone={estadoIa.modo_actual === 'ia' ? 'moss' : 'neutral'}>
                  {estadoIa.modo_actual === 'ia' ? 'IA activa' : 'Reglas locales'}
                </Badge>
              </div>
            </Notice>
          )}

          <Card
            className="max-w-2xl"
            title="Motor de retroalimentación y chat"
            description="Configura el proveedor de inteligencia artificial. Si se desactiva o no hay clave configurada, el sistema opera con el motor pedagógico por reglas."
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

                {llmMsg && <Notice tone={llmMsg.ok ? 'success' : 'danger'}>{llmMsg.texto}</Notice>}

                <FormFooter>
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
    </div>
  )
}

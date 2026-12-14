import { useEffect, useState } from 'react'
import { Check, X, Trash2 } from 'lucide-react'
import { API_BASE, fetchConSesion } from '../api.js'
import Spinner from './Spinner.jsx'
import SubNav from './SubNav.jsx'
import IntegracionesPanel from './IntegracionesPanel.jsx'
import { Button, Card, EmptyState, Field, Input, Notice, Select, Table, THead, Th, TBody, Tr, Td } from './ui'

const SECCIONES = [
  { id: 'docentes', label: 'Docentes' },
  { id: 'llm', label: 'Configuración LLM' },
  { id: 'palabras', label: 'Palabras prohibidas' },
  { id: 'integraciones', label: 'Integraciones' },
]

export default function AdminTab({ sesion, onSesionExpirada }) {
  const [seccionActiva, setSeccionActiva] = useState('docentes')

  const [docentes, setDocentes] = useState(null)
  const [docentesError, setDocentesError] = useState('')

  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [role, setRole] = useState('docente')
  const [crearMsg, setCrearMsg] = useState(null)

  const [llm, setLlm] = useState({ ai_provider: '', ai_model: '', ai_base_url: '', ai_enabled: false })
  const [llmKeys, setLlmKeys] = useState('--')
  const [apiKey, setApiKey] = useState('')
  const [llmMsg, setLlmMsg] = useState(null)

  const [palabras, setPalabras] = useState(null)
  const [palabrasError, setPalabrasError] = useState('')
  const [nuevaPalabra, setNuevaPalabra] = useState('')
  const [palabraMsg, setPalabraMsg] = useState(null)

  useEffect(() => {
    cargarDocentes()
    cargarConfigLlm()
    cargarPalabras()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  async function cargarDocentes() {
    try {
      const response = await fetchConSesion(`${API_BASE}/admin/docentes`, {}, sesion.token, onSesionExpirada)
      if (!response.ok) throw new Error(`Error: ${response.status}`)
      const data = await response.json()
      setDocentes(data)
      setDocentesError('')
    } catch (error) {
      setDocentesError('Error al cargar las cuentas.')
    }
  }

  async function crearDocente(event) {
    event.preventDefault()
    if (!username.trim() || !password) {
      setCrearMsg({ texto: 'Usuario y contraseña son obligatorios.', ok: false })
      return
    }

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
      if (!response.ok) {
        const detalle = await response.json().catch(() => ({}))
        throw new Error(detalle.detail || `Error: ${response.status}`)
      }

      setCrearMsg({ texto: 'Cuenta creada correctamente.', ok: true })
      setUsername('')
      setPassword('')
      cargarDocentes()
    } catch (error) {
      setCrearMsg({ texto: error.message, ok: false })
    }
  }

  async function toggleActivo(id, nuevoEstado) {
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
      if (!response.ok) {
        const detalle = await response.json().catch(() => ({}))
        throw new Error(detalle.detail || `Error: ${response.status}`)
      }
      cargarDocentes()
    } catch (error) {
      setDocentesError('Error al actualizar la cuenta: ' + error.message)
    }
  }

  async function cargarConfigLlm() {
    try {
      const response = await fetchConSesion(`${API_BASE}/admin/config/llm`, {}, sesion.token, onSesionExpirada)
      if (!response.ok) throw new Error(`Error: ${response.status}`)
      const data = await response.json()
      setLlm({
        ai_provider: data.ai_provider || '',
        ai_model: data.ai_model || '',
        ai_base_url: data.ai_base_url || '',
        ai_enabled: !!data.ai_enabled,
      })
      const keys = [
        data.openai_api_key ? `OpenAI: ${data.openai_api_key}` : null,
        data.anthropic_api_key ? `Anthropic: ${data.anthropic_api_key}` : null,
        data.gemini_api_key ? `Gemini: ${data.gemini_api_key}` : null,
        data.ai_api_key ? `Otro: ${data.ai_api_key}` : null,
      ].filter(Boolean)
      setLlmKeys(keys.length > 0 ? keys.join(' | ') : 'Ninguna configurada')
    } catch (error) {
      console.error('Error al cargar config LLM:', error)
    }
  }

  async function guardarConfigLlm(event) {
    event.preventDefault()
    const body = {
      ai_enabled: llm.ai_enabled,
      ai_provider: llm.ai_provider.trim() || null,
      ai_model: llm.ai_model.trim() || null,
      ai_base_url: llm.ai_base_url.trim() || null,
    }
    if (apiKey) {
      body.api_key = apiKey
    }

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
      if (!response.ok) {
        const detalle = await response.json().catch(() => ({}))
        throw new Error(detalle.detail || `Error: ${response.status}`)
      }

      setApiKey('')
      setLlmMsg({ texto: 'Configuración guardada.', ok: true })
      cargarConfigLlm()
    } catch (error) {
      setLlmMsg({ texto: error.message, ok: false })
    }
  }

  async function cargarPalabras() {
    try {
      const response = await fetchConSesion(`${API_BASE}/admin/palabras-prohibidas`, {}, sesion.token, onSesionExpirada)
      if (!response.ok) throw new Error(`Error: ${response.status}`)
      setPalabras(await response.json())
      setPalabrasError('')
    } catch (error) {
      setPalabrasError('Error al cargar las palabras prohibidas.')
    }
  }

  async function agregarPalabra(event) {
    event.preventDefault()
    if (!nuevaPalabra.trim()) {
      setPalabraMsg({ texto: 'Escribe una palabra.', ok: false })
      return
    }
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
      if (!response.ok) {
        const detalle = await response.json().catch(() => ({}))
        throw new Error(typeof detalle.detail === 'string' ? detalle.detail : `Error: ${response.status}`)
      }
      setPalabraMsg({ texto: 'Palabra agregada.', ok: true })
      setNuevaPalabra('')
      cargarPalabras()
    } catch (error) {
      setPalabraMsg({ texto: error.message, ok: false })
    }
  }

  async function borrarPalabra(id) {
    try {
      const response = await fetchConSesion(
        `${API_BASE}/admin/palabras-prohibidas/${id}`,
        { method: 'DELETE' },
        sesion.token,
        onSesionExpirada
      )
      if (!response.ok) {
        const detalle = await response.json().catch(() => ({}))
        throw new Error(typeof detalle.detail === 'string' ? detalle.detail : `Error: ${response.status}`)
      }
      setPalabraMsg({ texto: 'Palabra eliminada.', ok: true })
      cargarPalabras()
    } catch (error) {
      setPalabraMsg({ texto: 'Error al eliminar la palabra: ' + error.message, ok: false })
    }
  }

  return (
    <div className="flex flex-col gap-6">
      <SubNav secciones={SECCIONES} activa={seccionActiva} onChange={setSeccionActiva} />

      {seccionActiva === 'docentes' && (
        <>
          <Card title="Crear docente / admin">
            <form onSubmit={crearDocente} className="flex flex-col gap-4 max-w-md">
              <Field label="Usuario">
                <Input type="text" value={username} onChange={(event) => setUsername(event.target.value)} />
              </Field>
              <Field label="Contraseña">
                <Input
                  type="password"
                  autoComplete="new-password"
                  value={password}
                  onChange={(event) => setPassword(event.target.value)}
                />
              </Field>
              <Field label="Rol">
                <Select value={role} onChange={(event) => setRole(event.target.value)}>
                  <option value="docente">Docente</option>
                  <option value="admin">Admin</option>
                </Select>
              </Field>
              <Button type="submit" size="lg">
                Crear cuenta
              </Button>
              {crearMsg && <Notice tone={crearMsg.ok ? 'success' : 'danger'}>{crearMsg.texto}</Notice>}
            </form>
          </Card>

          <Card title="Cuentas existentes">
            {docentesError && <Notice tone="danger">{docentesError}</Notice>}
            {!docentes && !docentesError && <Spinner label="Cargando..." />}
            {docentes && docentes.length === 0 && <EmptyState>No hay cuentas creadas todavía.</EmptyState>}
            {docentes && docentes.length > 0 && (
              <Table>
                <THead>
                  <Th>Usuario</Th>
                  <Th>Rol</Th>
                  <Th>Estado</Th>
                  <Th />
                </THead>
                <TBody>
                  {docentes.map((d) => (
                    <Tr key={d.id}>
                      <Td>{d.username}</Td>
                      <Td>{d.role}</Td>
                      <Td>
                        <span className="inline-flex items-center gap-1.5">
                          {d.activo ? <Check size={14} className="text-moss-600" /> : <X size={14} className="text-danger" />}
                          {d.activo ? 'Activo' : 'Inactivo'}
                        </span>
                      </Td>
                      <Td align="right">
                        <Button variant="secondary" size="sm" onClick={() => toggleActivo(d.id, !d.activo)}>
                          {d.activo ? 'Desactivar' : 'Activar'}
                        </Button>
                      </Td>
                    </Tr>
                  ))}
                </TBody>
              </Table>
            )}
          </Card>
        </>
      )}

      {seccionActiva === 'llm' && (
        <Card title="Configuración de LLM">
          <form onSubmit={guardarConfigLlm} className="flex flex-col gap-4 max-w-md">
            <Field label="Proveedor (ai_provider)">
              <Input type="text" value={llm.ai_provider} onChange={(event) => setLlm({ ...llm, ai_provider: event.target.value })} />
            </Field>
            <Field label="Modelo (ai_model)">
              <Input type="text" value={llm.ai_model} onChange={(event) => setLlm({ ...llm, ai_model: event.target.value })} />
            </Field>
            <Field label="Base URL (ai_base_url)">
              <Input type="text" value={llm.ai_base_url} onChange={(event) => setLlm({ ...llm, ai_base_url: event.target.value })} />
            </Field>
            <label className="flex items-center gap-2 text-sm font-medium text-ink">
              <input
                type="checkbox"
                checked={llm.ai_enabled}
                onChange={(event) => setLlm({ ...llm, ai_enabled: event.target.checked })}
              />
              IA habilitada
            </label>
            <div className="flex flex-col gap-1.5">
              <span className="text-sm font-medium text-ink">API keys actuales (enmascaradas)</span>
              <p className="text-sm text-ink-muted break-words">{llmKeys}</p>
            </div>
            <Field label="Nueva API key (opcional)">
              <Input
                type="password"
                autoComplete="off"
                value={apiKey}
                onChange={(event) => setApiKey(event.target.value)}
                placeholder="Dejar vacío para no cambiarla"
              />
            </Field>
            <Button type="submit" size="lg">
              Guardar config LLM
            </Button>
            {llmMsg && <Notice tone={llmMsg.ok ? 'success' : 'danger'}>{llmMsg.texto}</Notice>}
          </form>
        </Card>
      )}

      {seccionActiva === 'integraciones' && <IntegracionesPanel sesion={sesion} onSesionExpirada={onSesionExpirada} />}

      {seccionActiva === 'palabras' && (
        <>
          <Card
            title="Agregar palabra prohibida"
            description="Los apodos del juego en vivo que contengan estas palabras se rechazan (no distingue mayúsculas)."
          >
            <form onSubmit={agregarPalabra} className="flex flex-col gap-4 max-w-md">
              <Field label="Palabra">
                <Input type="text" value={nuevaPalabra} onChange={(event) => setNuevaPalabra(event.target.value)} />
              </Field>
              <Button type="submit" size="lg">
                Agregar
              </Button>
              {palabraMsg && <Notice tone={palabraMsg.ok ? 'success' : 'danger'}>{palabraMsg.texto}</Notice>}
            </form>
          </Card>

          <Card title="Palabras prohibidas">
            {palabrasError && <Notice tone="danger">{palabrasError}</Notice>}
            {!palabras && !palabrasError && <Spinner label="Cargando..." />}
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
                  {palabras.map((p) => (
                    <Tr key={p.id}>
                      <Td>{p.palabra}</Td>
                      <Td>{p.creado_por || '--'}</Td>
                      <Td numeric>{new Date(p.creado_en).toLocaleString()}</Td>
                      <Td align="right">
                        <Button variant="danger" size="sm" onClick={() => borrarPalabra(p.id)}>
                          <Trash2 size={13} />
                          Eliminar
                        </Button>
                      </Td>
                    </Tr>
                  ))}
                </TBody>
              </Table>
            )}
          </Card>
        </>
      )}
    </div>
  )
}

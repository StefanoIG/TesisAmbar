import { useEffect, useState } from 'react'
import { Settings, Check, X, Users, KeyRound, AlertTriangle, Copy, Ban } from 'lucide-react'
import { API_BASE, fetchConSesion } from '../api.js'
import Spinner from './Spinner.jsx'
import SubNav from './SubNav.jsx'

const SECCIONES = [
  { id: 'docentes', label: 'Docentes', icon: Users },
  { id: 'llm', label: 'Configuración LLM', icon: Settings },
  { id: 'tokens', label: 'Tokens de integración', icon: KeyRound },
]

const PRESETS_TTL = [
  { label: '24 horas', horas: 24 },
  { label: '7 días', horas: 24 * 7 },
  { label: '30 días', horas: 24 * 30 },
  { label: '90 días', horas: 24 * 90 },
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

  const [tokens, setTokens] = useState(null)
  const [tokensError, setTokensError] = useState('')
  const [tokenLabel, setTokenLabel] = useState('')
  const [tokenTtlHoras, setTokenTtlHoras] = useState('24')
  const [tokenMsg, setTokenMsg] = useState(null)
  const [tokenGenerado, setTokenGenerado] = useState(null)
  const [copiado, setCopiado] = useState(false)

  useEffect(() => {
    cargarDocentes()
    cargarConfigLlm()
    cargarTokens()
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

  async function cargarTokens() {
    try {
      const response = await fetchConSesion(`${API_BASE}/admin/integraciones/tokens`, {}, sesion.token, onSesionExpirada)
      if (!response.ok) throw new Error(`Error: ${response.status}`)
      const data = await response.json()
      setTokens(data)
      setTokensError('')
    } catch (error) {
      setTokensError('Error al cargar los tokens.')
    }
  }

  async function generarToken(event) {
    event.preventDefault()
    const horas = parseInt(tokenTtlHoras || '0', 10)
    if (!tokenLabel.trim() || !horas || horas <= 0) {
      setTokenMsg({ texto: 'Nombre y duración en horas son obligatorios.', ok: false })
      return
    }

    try {
      const response = await fetchConSesion(
        `${API_BASE}/admin/integraciones/tokens`,
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ label: tokenLabel.trim(), ttl_horas: horas }),
        },
        sesion.token,
        onSesionExpirada
      )
      if (!response.ok) {
        const detalle = await response.json().catch(() => ({}))
        throw new Error(detalle.detail || `Error: ${response.status}`)
      }

      const data = await response.json()
      setTokenGenerado(data)
      setCopiado(false)
      setTokenMsg(null)
      setTokenLabel('')
      cargarTokens()
    } catch (error) {
      setTokenMsg({ texto: error.message, ok: false })
    }
  }

  async function copiarToken() {
    try {
      await navigator.clipboard.writeText(tokenGenerado.token)
      setCopiado(true)
    } catch (error) {
      setCopiado(false)
    }
  }

  async function revocarToken(id) {
    try {
      const response = await fetchConSesion(
        `${API_BASE}/admin/integraciones/tokens/${id}`,
        {
          method: 'PATCH',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ revocado: true }),
        },
        sesion.token,
        onSesionExpirada
      )
      if (!response.ok) {
        const detalle = await response.json().catch(() => ({}))
        throw new Error(detalle.detail || `Error: ${response.status}`)
      }
      cargarTokens()
    } catch (error) {
      setTokensError('Error al revocar el token: ' + error.message)
    }
  }

  return (
    <div className="bg-white rounded-xl shadow-sm border border-stone-200 p-6 flex flex-col gap-6">
      <div className="flex items-center gap-2">
        <Settings className="text-brand-700" size={20} />
        <h3 className="text-lg font-semibold text-stone-800">Panel admin</h3>
      </div>

      <SubNav secciones={SECCIONES} activa={seccionActiva} onChange={setSeccionActiva} />

      {seccionActiva === 'docentes' && (
        <>
          <section className="flex flex-col gap-3">
            <h4 className="font-semibold text-stone-800">Crear docente / admin</h4>
            <form onSubmit={crearDocente} className="flex flex-col gap-3 max-w-md">
              <div className="flex flex-col gap-1.5">
                <label className="text-sm font-semibold text-stone-700">Usuario</label>
                <input
                  type="text"
                  value={username}
                  onChange={(event) => setUsername(event.target.value)}
                  className="border-2 border-stone-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-brand-500"
                />
              </div>
              <div className="flex flex-col gap-1.5">
                <label className="text-sm font-semibold text-stone-700">Contraseña</label>
                <input
                  type="password"
                  autoComplete="new-password"
                  value={password}
                  onChange={(event) => setPassword(event.target.value)}
                  className="border-2 border-stone-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-brand-500"
                />
              </div>
              <div className="flex flex-col gap-1.5">
                <label className="text-sm font-semibold text-stone-700">Rol</label>
                <select
                  value={role}
                  onChange={(event) => setRole(event.target.value)}
                  className="border-2 border-stone-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-brand-500"
                >
                  <option value="docente">Docente</option>
                  <option value="admin">Admin</option>
                </select>
              </div>
              <button type="submit" className="bg-brand-700 hover:bg-brand-800 text-white rounded-lg py-2.5 text-sm font-semibold">
                Crear cuenta
              </button>
              {crearMsg && (
                <p className={`text-sm ${crearMsg.ok ? 'text-green-600' : 'text-red-600'}`}>{crearMsg.texto}</p>
              )}
            </form>
          </section>

          <section>
            <h4 className="font-semibold text-stone-800 mb-3">Cuentas existentes</h4>
            {docentesError && <p className="text-sm text-red-600">{docentesError}</p>}
            {!docentes && !docentesError && <Spinner label="Cargando..." />}
            {docentes && docentes.length === 0 && <p className="text-sm text-stone-500">No hay cuentas creadas todavía.</p>}
            {docentes && docentes.length > 0 && (
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="text-left text-xs font-semibold text-stone-500 uppercase tracking-wide border-b border-stone-200">
                      <th className="px-3 py-2.5">Usuario</th>
                      <th className="px-3 py-2.5">Rol</th>
                      <th className="px-3 py-2.5">Estado</th>
                      <th className="px-3 py-2.5"></th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-stone-100">
                    {docentes.map((d) => (
                      <tr key={d.id} className="hover:bg-stone-50 transition-colors">
                        <td className="px-3 py-2.5">{d.username}</td>
                        <td className="px-3 py-2.5">{d.role}</td>
                        <td className="px-3 py-2.5 flex items-center gap-1.5">
                          {d.activo ? <Check size={14} className="text-green-600" /> : <X size={14} className="text-red-500" />}
                          {d.activo ? 'Activo' : 'Inactivo'}
                        </td>
                        <td className="px-3 py-2.5">
                          <button
                            onClick={() => toggleActivo(d.id, !d.activo)}
                            className="bg-brand-700 hover:bg-brand-800 text-white rounded-lg px-3 py-1.5 text-xs font-medium"
                          >
                            {d.activo ? 'Desactivar' : 'Activar'}
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        </>
      )}

      {seccionActiva === 'llm' && (
        <section>
          <h4 className="font-semibold text-stone-800 mb-3">Configuración de LLM</h4>
          <form onSubmit={guardarConfigLlm} className="flex flex-col gap-3 max-w-md">
            <div className="flex flex-col gap-1.5">
              <label className="text-sm font-semibold text-stone-700">Proveedor (ai_provider)</label>
              <input
                type="text"
                value={llm.ai_provider}
                onChange={(event) => setLlm({ ...llm, ai_provider: event.target.value })}
                className="border-2 border-stone-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-brand-500"
              />
            </div>
            <div className="flex flex-col gap-1.5">
              <label className="text-sm font-semibold text-stone-700">Modelo (ai_model)</label>
              <input
                type="text"
                value={llm.ai_model}
                onChange={(event) => setLlm({ ...llm, ai_model: event.target.value })}
                className="border-2 border-stone-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-brand-500"
              />
            </div>
            <div className="flex flex-col gap-1.5">
              <label className="text-sm font-semibold text-stone-700">Base URL (ai_base_url)</label>
              <input
                type="text"
                value={llm.ai_base_url}
                onChange={(event) => setLlm({ ...llm, ai_base_url: event.target.value })}
                className="border-2 border-stone-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-brand-500"
              />
            </div>
            <label className="flex items-center gap-2 text-sm font-semibold text-stone-700">
              <input
                type="checkbox"
                checked={llm.ai_enabled}
                onChange={(event) => setLlm({ ...llm, ai_enabled: event.target.checked })}
              />
              IA habilitada
            </label>
            <div className="flex flex-col gap-1.5">
              <label className="text-sm font-semibold text-stone-700">API keys actuales (enmascaradas)</label>
              <p className="text-sm text-stone-500">{llmKeys}</p>
            </div>
            <div className="flex flex-col gap-1.5">
              <label className="text-sm font-semibold text-stone-700">Nueva API key (opcional)</label>
              <input
                type="password"
                autoComplete="off"
                value={apiKey}
                onChange={(event) => setApiKey(event.target.value)}
                placeholder="Dejar vacío para no cambiarla"
                className="border-2 border-stone-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-brand-500"
              />
            </div>
            <button type="submit" className="bg-brand-700 hover:bg-brand-800 text-white rounded-lg py-2.5 text-sm font-semibold">
              Guardar config LLM
            </button>
            {llmMsg && <p className={`text-sm ${llmMsg.ok ? 'text-green-600' : 'text-red-600'}`}>{llmMsg.texto}</p>}
          </form>
        </section>
      )}

      {seccionActiva === 'tokens' && (
        <>
          <section className="flex flex-col gap-3">
            <h4 className="font-semibold text-stone-800">Generar token nuevo</h4>
            <form onSubmit={generarToken} className="flex flex-col gap-3 max-w-md">
              <div className="flex flex-col gap-1.5">
                <label className="text-sm font-semibold text-stone-700">Nombre</label>
                <input
                  type="text"
                  value={tokenLabel}
                  onChange={(event) => setTokenLabel(event.target.value)}
                  placeholder="Ej: Kahoot - Colegio San Martín"
                  className="border-2 border-stone-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-brand-500"
                />
              </div>
              <div className="flex flex-col gap-1.5">
                <label className="text-sm font-semibold text-stone-700">Duración</label>
                <div className="flex flex-wrap gap-1.5">
                  {PRESETS_TTL.map((preset) => (
                    <button
                      key={preset.horas}
                      type="button"
                      onClick={() => setTokenTtlHoras(String(preset.horas))}
                      className={`rounded-full px-3.5 py-1.5 text-sm font-medium transition-colors ${
                        Number(tokenTtlHoras) === preset.horas
                          ? 'bg-brand-700 text-white'
                          : 'bg-stone-100 text-stone-600 hover:bg-stone-200'
                      }`}
                    >
                      {preset.label}
                    </button>
                  ))}
                </div>
                <div className="flex items-center gap-2">
                  <input
                    type="number"
                    min="1"
                    value={tokenTtlHoras}
                    onChange={(event) => setTokenTtlHoras(event.target.value)}
                    className="border-2 border-stone-200 rounded-lg px-3 py-2 text-sm w-32 focus:outline-none focus:border-brand-500"
                  />
                  <span className="text-sm text-stone-500">horas (podés escribir un valor personalizado)</span>
                </div>
              </div>
              <button type="submit" className="bg-brand-700 hover:bg-brand-800 text-white rounded-lg py-2.5 text-sm font-semibold">
                Generar token
              </button>
              {tokenMsg && (
                <p className={`text-sm ${tokenMsg.ok ? 'text-green-600' : 'text-red-600'}`}>{tokenMsg.texto}</p>
              )}
            </form>
          </section>

          {tokenGenerado && (
            <section className="bg-amber-50 border-l-4 border-amber-500 rounded-lg p-4 flex flex-col gap-2.5 max-w-md">
              <div className="flex items-start gap-2 text-sm text-stone-800">
                <AlertTriangle size={16} className="text-amber-600 shrink-0 mt-0.5" />
                <span>Copiá este token ahora — no se va a volver a mostrar.</span>
              </div>
              <code className="bg-white border border-stone-200 rounded-lg px-3 py-2 text-xs break-all select-all">
                {tokenGenerado.token}
              </code>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={copiarToken}
                  className="flex items-center gap-1.5 bg-stone-700 hover:bg-stone-800 text-white rounded-lg px-3 py-1.5 text-xs font-medium"
                >
                  <Copy size={13} />
                  {copiado ? 'Copiado' : 'Copiar'}
                </button>
                <button
                  type="button"
                  onClick={() => setTokenGenerado(null)}
                  className="bg-stone-100 hover:bg-stone-200 text-stone-600 rounded-lg px-3 py-1.5 text-xs font-medium"
                >
                  Listo, ocultar
                </button>
              </div>
            </section>
          )}

          <section>
            <h4 className="font-semibold text-stone-800 mb-3">Tokens existentes</h4>
            {tokensError && <p className="text-sm text-red-600">{tokensError}</p>}
            {!tokens && !tokensError && <Spinner label="Cargando..." />}
            {tokens && tokens.length === 0 && <p className="text-sm text-stone-500">No hay tokens generados todavía.</p>}
            {tokens && tokens.length > 0 && (
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="text-left text-xs font-semibold text-stone-500 uppercase tracking-wide border-b border-stone-200">
                      <th className="px-3 py-2.5">Nombre</th>
                      <th className="px-3 py-2.5">Creado</th>
                      <th className="px-3 py-2.5">Expira</th>
                      <th className="px-3 py-2.5">Estado</th>
                      <th className="px-3 py-2.5"></th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-stone-100">
                    {tokens.map((t) => {
                      const activo = !t.revocado && !t.expirado
                      return (
                        <tr key={t.id} className="hover:bg-stone-50 transition-colors">
                          <td className="px-3 py-2.5">{t.label}</td>
                          <td className="px-3 py-2.5">{new Date(t.creado_en).toLocaleString()}</td>
                          <td className="px-3 py-2.5">{new Date(t.expira_en).toLocaleString()}</td>
                          <td className="px-3 py-2.5">
                            {activo && <span className="text-green-600 font-medium">Activo</span>}
                            {t.revocado && <span className="text-red-600 font-medium">Revocado</span>}
                            {!t.revocado && t.expirado && <span className="text-amber-600 font-medium">Expirado</span>}
                          </td>
                          <td className="px-3 py-2.5">
                            {activo && (
                              <button
                                onClick={() => revocarToken(t.id)}
                                className="flex items-center gap-1.5 bg-red-600 hover:bg-red-700 text-white rounded-lg px-3 py-1.5 text-xs font-medium"
                              >
                                <Ban size={13} />
                                Revocar
                              </button>
                            )}
                          </td>
                        </tr>
                      )
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        </>
      )}
    </div>
  )
}

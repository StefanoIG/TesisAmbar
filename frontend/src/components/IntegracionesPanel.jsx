import { useCallback, useEffect, useRef, useState } from 'react'
import { AlertTriangle, ChevronDown, ChevronRight, KeyRound } from 'lucide-react'
import { API_BASE, enviarJson, formatearFecha, pedirJson } from '../api.js'
import { DURATION, EASE, useEntrance, useStagger } from '../motion.js'
import Spinner from './Spinner.jsx'
import { Badge, Button, Card, Chip, CopyButton, EmptyState, Field, FormFooter, Input, Notice, Switch, Table, THead, Th, TBody, Tr, Td } from './ui'

const TTL_PRESETS = [
  { label: '24 horas', horas: 24 },
  { label: '7 días', horas: 24 * 7 },
  { label: '30 días', horas: 24 * 30 },
]

export default function IntegracionesPanel({ sesion, onSesionExpirada }) {
  return (
    <div className="flex flex-col gap-6">
      <Notice tone="warning" icon={AlertTriangle}>
        Interfaces listas para recibir calificaciones automáticamente desde plataformas externas. Las APIs oficiales
        (p. ej. Kahoot Results API) requieren planes de pago; por eso permanecen desactivadas hasta que las habilites.
      </Notice>
      <Plataformas sesion={sesion} onSesionExpirada={onSesionExpirada} />
      <Tokens sesion={sesion} onSesionExpirada={onSesionExpirada} />
    </div>
  )
}

function Plataformas({ sesion, onSesionExpirada }) {
  const [lista, setLista] = useState(null)
  const [error, setError] = useState('')
  const [guardando, setGuardando] = useState(null)
  const listRef = useRef(null)

  useStagger(
    listRef,
    '[data-plataforma-card]',
    { y: 10, step: 55, duration: DURATION.normal, ease: EASE.out, enabled: Boolean(lista?.length) },
    [lista?.length]
  )

  const cargar = useCallback(async () => {
    try {
      setLista(await pedirJson('/admin/integraciones', sesion, onSesionExpirada, 'No se pudieron cargar las integraciones.'))
      setError('')
    } catch (err) {
      setError(err.message)
    }
  }, [sesion, onSesionExpirada])

  useEffect(() => {
    cargar()
  }, [cargar])

  async function cambiar(plataforma, habilitada) {
    setGuardando(plataforma)
    setError('')
    try {
      const actualizada = await enviarJson('PUT', `/admin/integraciones/${plataforma}`, { habilitada }, sesion, onSesionExpirada, 'No se pudo cambiar el estado.')
      setLista((prev) => prev.map((p) => (p.plataforma === plataforma ? { ...p, ...actualizada, habilitada } : p)))
    } catch (err) {
      setError(err.message)
    } finally {
      setGuardando(null)
    }
  }

  if (!lista && !error) return <Spinner label="Cargando integraciones..." />
  return (
    <div ref={listRef} className="flex flex-col gap-4">
      {error && <Notice tone="danger">{error}</Notice>}
      {lista?.map((p) => (
        <div key={p.plataforma} data-plataforma-card="">
          <TarjetaPlataforma p={p} guardando={guardando === p.plataforma} onCambiar={(v) => cambiar(p.plataforma, v)} />
        </div>
      ))}
    </div>
  )
}

function TarjetaPlataforma({ p, guardando, onCambiar }) {
  const [abierto, setAbierto] = useState(false)
  const jsonRef = useRef(null)
  const origen = API_BASE || (typeof window !== 'undefined' ? window.location.origin : '')
  const url = `${origen}${p.endpoint}`
  const Chevron = abierto ? ChevronDown : ChevronRight

  useEntrance(jsonRef, { y: 6, duration: DURATION.fast, ease: EASE.out, enabled: abierto }, [abierto])
  return (
    <Card bodyClassName="px-6 py-5 gap-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2">
          <h3 className="font-display text-xl font-medium text-ink">{p.nombre}</h3>
          {p.requiere_plan_pago && <Badge tone="warning">Requiere plan de pago</Badge>}
        </div>
        <div className="flex items-center gap-2.5">
          <span className="text-sm text-ink-muted" id={`estado-${p.plataforma}`}>
            {p.habilitada ? 'Habilitada' : 'Desactivada'}
          </span>
          <Switch checked={p.habilitada} onChange={onCambiar} disabled={guardando} label={`Habilitar integración con ${p.nombre}`} />
        </div>
      </div>

      <div className="flex flex-col gap-1.5">
        <span className="text-xs font-medium text-ink-muted uppercase tracking-wide">
          Dirección de recepción (POST · encabezado X-Role-Token)
        </span>
        <p className="text-xs text-ink-muted">
          Configura esta dirección en el servicio externo que enviará los puntajes de los estudiantes.
        </p>
        <div className="flex flex-wrap items-center gap-2">
          <code className="font-mono text-xs bg-paper border border-line rounded-md px-2.5 py-1.5 break-all">{url}</code>
          <CopyButton texto={url} label={`Copiar dirección de ${p.nombre}`} />
        </div>
      </div>

      <div>
        <button
          type="button"
          aria-expanded={abierto}
          onClick={() => setAbierto((v) => !v)}
          className="inline-flex items-center gap-1 text-sm font-medium text-ink-muted hover:text-ink rounded-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-moss-300"
        >
          <Chevron size={15} />
          Ver estructura de datos esperada (JSON)
        </button>
        {abierto && (
          <pre ref={jsonRef} className="mt-2 font-mono text-xs bg-paper border border-line rounded-lg p-4 overflow-x-auto">
            {JSON.stringify(p.formato_payload, null, 2)}
          </pre>
        )}
      </div>

      {p.nota && <p className="text-sm text-ink-muted">{p.nota}</p>}
    </Card>
  )
}

function estadoToken(t) {
  if (t.revocado) return { tono: 'danger', texto: 'Revocado' }
  if (t.expirado) return { tono: 'neutral', texto: 'Expirado' }
  return { tono: 'moss', texto: 'Activo' }
}

function Tokens({ sesion, onSesionExpirada }) {
  const [tokens, setTokens] = useState(null)
  const [error, setError] = useState('')
  const [label, setLabel] = useState('')
  const [horas, setHoras] = useState(24)
  const [creando, setCreando] = useState(false)
  const [generado, setGenerado] = useState(null)
  const [confirmando, setConfirmando] = useState(null)
  const [revocandoId, setRevocandoId] = useState(null)
  const generadoRef = useRef(null)

  useEntrance(generadoRef, { y: 8, duration: DURATION.normal, ease: EASE.out, enabled: Boolean(generado) }, [generado])

  const cargar = useCallback(async () => {
    try {
      setTokens(await pedirJson('/admin/integraciones/tokens', sesion, onSesionExpirada, 'No se pudieron cargar los tokens.'))
    } catch (err) {
      setError(err.message)
    }
  }, [sesion, onSesionExpirada])

  useEffect(() => {
    cargar()
  }, [cargar])

  async function crear(event) {
    event.preventDefault()
    if (!label.trim()) return setError('Escribe un nombre para el token.')
    if (!horas || horas <= 0) return setError('La duración debe ser mayor que cero.')
    setCreando(true)
    setError('')
    try {
      setGenerado(await enviarJson('POST', '/admin/integraciones/tokens', { label: label.trim(), ttl_horas: Number(horas) }, sesion, onSesionExpirada, 'No se pudo crear el token.'))
      setLabel('')
      await cargar()
    } catch (err) {
      setError(err.message)
    } finally {
      setCreando(false)
    }
  }

  async function revocar(id) {
    setRevocandoId(id)
    setError('')
    try {
      await enviarJson('PATCH', `/admin/integraciones/tokens/${id}`, { revocado: true }, sesion, onSesionExpirada, 'No se pudo revocar el token.')
      setConfirmando(null)
      await cargar()
    } catch (err) {
      setError(err.message)
    } finally {
      setRevocandoId(null)
    }
  }

  return (
    <Card
      title="Claves de acceso (tokens)"
      icon={KeyRound}
      description="Genera una clave temporal para autorizar a servicios externos a enviar resultados. El servicio debe incluirla en el encabezado X-Role-Token."
    >
      <form onSubmit={crear} noValidate className="flex flex-col gap-4 max-w-2xl">
        <Field label="Nombre identificativo">
          <Input
            type="text"
            value={label}
            onChange={(e) => setLabel(e.target.value)}
            placeholder="Ej. Conector Kahoot semestre 2026-1"
            disabled={creando}
          />
        </Field>
        <div className="flex flex-col gap-1.5">
          <span className="text-sm font-medium text-ink">Vigencia</span>
          <div className="flex flex-wrap items-center gap-2">
            {TTL_PRESETS.map((preset) => (
              <Chip key={preset.horas} active={Number(horas) === preset.horas} disabled={creando} onClick={() => setHoras(preset.horas)}>
                {preset.label}
              </Chip>
            ))}
            <Input
              type="number"
              min="1"
              fullWidth={false}
              aria-label="Duración en horas"
              value={horas}
              disabled={creando}
              onChange={(e) => setHoras(e.target.value)}
              className="w-24"
            />
            <span className="text-xs text-ink-muted">horas</span>
          </div>
        </div>
        {error && <Notice tone="danger">{error}</Notice>}
        <FormFooter>
          <Button type="submit" disabled={creando}>
            {creando ? 'Generando...' : 'Generar token'}
          </Button>
        </FormFooter>
      </form>

      {generado && (
        <div ref={generadoRef} className="border border-ochre/40 bg-ochre-50 rounded-lg p-4 flex flex-col gap-3" role="status">
          <p className="text-sm font-medium text-ink">Token «{generado.label}» generado</p>
          <div className="flex flex-wrap items-center gap-2">
            <code className="font-mono text-xs bg-surface border border-line rounded-md px-2.5 py-1.5 break-all">{generado.token}</code>
            <CopyButton texto={generado.token} label="Copiar token" />
          </div>
          <Notice tone="warning" icon={AlertTriangle}>
            Cópialo ahora: no se vuelve a mostrar. Si lo pierdes, revoca este token y genera otro.
          </Notice>
          <div>
            <Button variant="secondary" size="sm" onClick={() => setGenerado(null)}>
              Ya lo copié
            </Button>
          </div>
        </div>
      )}

      {!tokens && !error && <Spinner label="Cargando tokens..." />}
      {tokens && tokens.length === 0 && <EmptyState>Todavía no hay tokens generados.</EmptyState>}
      {tokens && tokens.length > 0 && (
        <Table>
          <THead>
            <Th>Nombre</Th>
            <Th>Creado</Th>
            <Th>Expira</Th>
            <Th>Estado</Th>
            <Th />
          </THead>
          <TBody>
            {tokens.map((t) => {
              const estado = estadoToken(t)
              const revocando = revocandoId === t.id
              return (
                <Tr key={t.id}>
                  <Td className="font-medium">{t.label}</Td>
                  <Td numeric>{formatearFecha(t.creado_en)}</Td>
                  <Td numeric>{formatearFecha(t.expira_en)}</Td>
                  <Td>
                    <Badge tone={estado.tono}>{estado.texto}</Badge>
                  </Td>
                  <Td align="right">
                    {t.revocado || t.expirado ? null : confirmando === t.id ? (
                      <span className="inline-flex items-center gap-2">
                        <span className="text-xs text-ink-muted">¿Revocar?</span>
                        <Button variant="danger" size="sm" disabled={revocando} onClick={() => revocar(t.id)}>
                          {revocando ? 'Revocando...' : 'Sí, revocar'}
                        </Button>
                        <Button variant="secondary" size="sm" disabled={revocando} onClick={() => setConfirmando(null)}>
                          Cancelar
                        </Button>
                      </span>
                    ) : (
                      <Button variant="ghost" size="sm" onClick={() => setConfirmando(t.id)}>
                        Revocar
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
  )
}

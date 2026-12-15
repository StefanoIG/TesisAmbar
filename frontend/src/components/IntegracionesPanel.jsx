import { useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react'
import {
  AlertTriangle,
  Check,
  ChevronDown,
  ChevronRight,
  Copy,
  HelpCircle,
  KeyRound,
  Link2,
  Sparkles,
} from 'lucide-react'
import { API_BASE, copiarTexto, enviarJson, formatearFecha, pedirJson } from '../api.js'
import { DURATION, EASE, popElement, useEntrance, useStagger } from '../motion.js'
import Spinner from './Spinner.jsx'
import {
  Badge,
  Button,
  Card,
  Chip,
  CopyButton,
  EmptyState,
  Field,
  FormFooter,
  Input,
  Notice,
  Switch,
  Table,
  THead,
  Th,
  TBody,
  Tr,
  Td,
} from './ui'

const TTL_PRESETS = [
  { label: '24 horas', horas: 24 },
  { label: '7 días', horas: 24 * 7 },
  { label: '30 días', horas: 24 * 30 },
  { label: '90 días', horas: 24 * 90 },
]

const PASOS_GUIA = [
  {
    numero: '01',
    texto: 'Activa la plataforma que usa tu institución.',
  },
  {
    numero: '02',
    texto: 'Crea una llave de acceso temporal abajo.',
  },
  {
    numero: '03',
    texto: 'Copia el resumen para soporte técnico y envíaselo a quien administra los sistemas de tu escuela.',
  },
]

const DESCRIPCIONES_PLATAFORMA = {
  kahoot:
    'Recibe automáticamente los resultados de partidas de Kahoot cuando tu institución cuenta con licencia Enterprise y soporte configura la conexión.',
  quizizz:
    'Recibe automáticamente los resultados de actividades de Quizizz cuando tu institución dispone de un plan compatible y soporte configura la conexión.',
  classcraft:
    'Recibe automáticamente los puntajes de Classcraft cuando tu institución dispone de acceso institucional y soporte configura la conexión.',
}

function descripcionDePlataforma(p) {
  return (
    DESCRIPCIONES_PLATAFORMA[p.plataforma] ||
    `Recibe automáticamente los resultados de ${p.nombre} cuando tu institución dispone de una licencia compatible y soporte configura la conexión.`
  )
}

function construirInstruccionesSoporte(p, url, jsonEjemplo) {
  const lineas = [
    'Hola equipo de soporte técnico,',
    '',
    `Necesitamos configurar la conexión automática de ${p.nombre} con nuestra plataforma educativa para recibir los puntajes de los estudiantes.`,
    '',
    'Datos técnicos para la configuración:',
    `- Plataforma: ${p.nombre}`,
    `- Estado actual en la plataforma: ${p.habilitada ? 'Activa' : 'Apagada (avísanos cuando esté lista para activarla)'}`,
    `- Dirección de recepción (POST): ${url}`,
    '- Encabezado requerido: X-Role-Token: <pegar aquí la llave de acceso temporal>',
  ]

  if (p.nota) {
    lineas.push(`- Nota técnica: ${p.nota}`)
  }

  lineas.push(
    '',
    'Estructura JSON esperada:',
    jsonEjemplo,
    '',
    'La llave de acceso temporal se comparte por separado desde la sección «Llaves de acceso para soporte técnico».'
  )

  return lineas.join('\n')
}

function BotonCopiar({
  texto,
  etiqueta,
  etiquetaCopiado = 'Copiado',
  ariaLabel,
  variant = 'secondary',
  size = 'sm',
  className = '',
}) {
  const [copiado, setCopiado] = useState(false)
  const timerRef = useRef(null)
  const iconRef = useRef(null)

  useEffect(() => {
    return () => {
      if (timerRef.current) clearTimeout(timerRef.current)
    }
  }, [])

  useLayoutEffect(() => {
    if (!copiado || !iconRef.current) return undefined
    const anim = popElement(iconRef.current, { fromScale: 0.6 })
    return () => {
      try {
        anim?.revert()
      } catch {
        // ignore
      }
    }
  }, [copiado])

  async function copiar() {
    if (await copiarTexto(texto)) {
      setCopiado(true)
      if (timerRef.current) clearTimeout(timerRef.current)
      timerRef.current = setTimeout(() => setCopiado(false), 2000)
    }
  }

  return (
    <Button
      variant={variant}
      size={size}
      onClick={copiar}
      aria-label={ariaLabel || etiqueta}
      className={className}
    >
      <span ref={iconRef} className="inline-flex items-center">
        {copiado ? (
          <Check size={14} aria-hidden="true" className="text-moss-600" />
        ) : (
          <Copy size={14} aria-hidden="true" />
        )}
      </span>
      <span aria-live="polite">{copiado ? etiquetaCopiado : etiqueta}</span>
    </Button>
  )
}

export default function IntegracionesPanel({ sesion, onSesionExpirada }) {
  return (
    <div className="flex flex-col gap-6">
      <GuiaIntegraciones />
      <Plataformas sesion={sesion} onSesionExpirada={onSesionExpirada} />
      <Tokens sesion={sesion} onSesionExpirada={onSesionExpirada} />
    </div>
  )
}

function GuiaIntegraciones() {
  const cardRef = useRef(null)
  const stepsRef = useRef(null)

  useEntrance(cardRef, { y: 10, duration: DURATION.normal, ease: EASE.out }, [])
  useStagger(
    stepsRef,
    '[data-guia-paso]',
    { y: 8, step: 60, start: 90, duration: DURATION.normal, ease: EASE.out },
    []
  )

  return (
    <div ref={cardRef}>
      <Card
        title="Cómo conectar plataformas externas"
        icon={Link2}
        description="Conecta herramientas de juegos educativos con licencia institucional para ahorrar trabajo manual de registro."
      >
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div className="rounded-lg border border-line bg-paper/55 px-4 py-3.5 flex flex-col gap-1.5">
            <p className="text-sm font-semibold text-ink flex items-center gap-1.5">
              <Sparkles size={15} className="text-moss-600 shrink-0" aria-hidden="true" />
              ¿Para qué sirve?
            </p>
            <p className="text-sm text-ink-muted leading-relaxed">
              Permite que los puntajes de juegos realizados en Kahoot, Quizizz o Classcraft se sumen automáticamente al
              progreso de cada estudiante sin cargar notas a mano.
            </p>
          </div>

          <div className="rounded-lg border border-line bg-paper/55 px-4 py-3.5 flex flex-col gap-1.5">
            <p className="text-sm font-semibold text-ink flex items-center gap-1.5">
              <HelpCircle size={15} className="text-ochre-600 shrink-0" aria-hidden="true" />
              ¿No tienes licencia institucional?
            </p>
            <p className="text-sm text-ink-muted leading-relaxed">
              No hace falta activar nada aquí: puedes usar el{' '}
              <strong className="font-semibold text-ink">Juego en vivo integrado</strong> de esta plataforma o subir las
              notas en Excel desde <strong className="font-semibold text-ink">Carga masiva</strong>.
            </p>
          </div>
        </div>

        <div className="flex flex-col gap-2.5">
          <p className="text-xs font-semibold uppercase tracking-wide text-ink-muted">
            Pasos para ponerlo en marcha
          </p>
          <ol ref={stepsRef} className="grid grid-cols-1 md:grid-cols-3 gap-3">
            {PASOS_GUIA.map((paso) => (
              <li
                key={paso.numero}
                data-guia-paso=""
                className="rounded-lg border border-line bg-surface px-4 py-3.5 flex flex-col gap-2"
              >
                <span className="self-start font-display text-xs font-semibold text-moss-700 bg-moss-50 border border-moss-200 rounded-md px-2 py-0.5 tnum">
                  {paso.numero}
                </span>
                <p className="text-sm text-ink leading-relaxed">{paso.texto}</p>
              </li>
            ))}
          </ol>
        </div>
      </Card>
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
      setLista(
        await pedirJson('/admin/integraciones', sesion, onSesionExpirada, 'No se pudieron cargar las integraciones.')
      )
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
      const actualizada = await enviarJson(
        'PUT',
        `/admin/integraciones/${plataforma}`,
        { habilitada },
        sesion,
        onSesionExpirada,
        'No se pudo cambiar el estado.'
      )
      setLista((prev) => prev.map((p) => (p.plataforma === plataforma ? { ...p, ...actualizada, habilitada } : p)))
    } catch (err) {
      setError(err.message)
    } finally {
      setGuardando(null)
    }
  }

  if (!lista && !error) return <Spinner label="Cargando plataformas..." />
  return (
    <section className="flex flex-col gap-3">
      <div className="flex flex-col gap-0.5 px-0.5">
        <h2 className="font-display text-lg font-medium text-ink">Plataformas disponibles</h2>
        <p className="text-sm text-ink-muted">
          Activa solo las herramientas con las que cuenta tu institución y comparte el resumen con tu equipo de soporte.
        </p>
      </div>
      <div ref={listRef} className="flex flex-col gap-4">
        {error && <Notice tone="danger">{error}</Notice>}
        {lista?.map((p) => (
          <div key={p.plataforma} data-plataforma-card="">
            <TarjetaPlataforma
              p={p}
              guardando={guardando === p.plataforma}
              onCambiar={(v) => cambiar(p.plataforma, v)}
            />
          </div>
        ))}
      </div>
    </section>
  )
}

function TarjetaPlataforma({ p, guardando, onCambiar }) {
  const [abierto, setAbierto] = useState(false)
  const drawerRef = useRef(null)
  const estadoRef = useRef(null)
  const estadoMontadoRef = useRef(false)

  const origen = API_BASE || (typeof window !== 'undefined' ? window.location.origin : '')
  const url = `${origen}${p.endpoint}`
  const jsonEjemplo = JSON.stringify(p.formato_payload ?? {}, null, 2)
  const mensajeSoporte = construirInstruccionesSoporte(p, url, jsonEjemplo)
  const Chevron = abierto ? ChevronDown : ChevronRight

  useEntrance(drawerRef, { y: 6, duration: DURATION.fast, ease: EASE.out, enabled: abierto }, [abierto])

  useLayoutEffect(() => {
    if (!estadoRef.current) return undefined
    if (!estadoMontadoRef.current) {
      estadoMontadoRef.current = true
      return undefined
    }
    const anim = popElement(estadoRef.current, { fromScale: 0.86 })
    return () => {
      try {
        anim?.revert()
      } catch {
        // ignore
      }
    }
  }, [p.habilitada])

  return (
    <Card
      className={p.habilitada ? 'border-moss-300 transition-colors' : 'transition-colors'}
      bodyClassName="px-6 py-5 gap-4"
    >
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2">
          <h3 className="font-display text-xl font-medium text-ink">{p.nombre}</h3>
          {p.requiere_plan_pago && <Badge tone="warning">Requiere licencia institucional</Badge>}
        </div>

        <div className="flex items-center gap-2.5">
          <span ref={estadoRef} id={`estado-${p.plataforma}`} className="inline-flex">
            <Badge tone={p.habilitada ? 'moss' : 'neutral'}>{p.habilitada ? 'Activa' : 'Apagada'}</Badge>
          </span>
          <Switch
            checked={p.habilitada}
            onChange={onCambiar}
            disabled={guardando}
            label={`Activar conexión con ${p.nombre}`}
          />
        </div>
      </div>

      <p className="text-sm text-ink-muted leading-relaxed max-w-prose">{descripcionDePlataforma(p)}</p>

      <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
        <BotonCopiar
          texto={mensajeSoporte}
          etiqueta="Copiar instrucciones para soporte"
          etiquetaCopiado="Instrucciones copiadas"
          ariaLabel={`Copiar instrucciones de ${p.nombre} para soporte técnico`}
        />

        <button
          type="button"
          aria-expanded={abierto}
          onClick={() => setAbierto((v) => !v)}
          className="inline-flex items-center gap-1 text-xs font-medium text-ink-muted hover:text-ink transition-colors rounded-sm py-1 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-moss-300"
        >
          <Chevron size={14} aria-hidden="true" />
          Detalles técnicos (solo para soporte / TI)
        </button>
      </div>

      {abierto && (
        <div
          ref={drawerRef}
          className="rounded-lg border border-line bg-paper/65 p-4 flex flex-col gap-4"
        >
          <div className="flex flex-col gap-1.5">
            <span className="text-xs font-semibold uppercase tracking-wide text-ink-muted">
              Dirección de recepción (POST · encabezado X-Role-Token)
            </span>
            <div className="flex flex-wrap items-center gap-2">
              <code className="font-mono text-xs bg-surface border border-line rounded-md px-2.5 py-1.5 break-all">
                {url}
              </code>
              <CopyButton texto={url} label={`Copiar dirección de ${p.nombre}`} />
            </div>
          </div>

          {p.nota && (
            <div className="flex flex-col gap-1">
              <span className="text-xs font-semibold uppercase tracking-wide text-ink-muted">Nota técnica</span>
              <p className="text-xs text-ink-muted leading-relaxed">{p.nota}</p>
            </div>
          )}

          <div className="flex flex-col gap-1.5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="text-xs font-semibold uppercase tracking-wide text-ink-muted">
                Estructura de datos esperada (JSON)
              </span>
              <CopyButton texto={jsonEjemplo} label={`Copiar estructura JSON de ${p.nombre}`} />
            </div>
            <pre className="font-mono text-xs bg-surface border border-line rounded-lg p-3.5 overflow-x-auto text-ink">
              {jsonEjemplo}
            </pre>
          </div>
        </div>
      )}
    </Card>
  )
}

function estadoLlave(t) {
  if (t.revocado) return { tono: 'danger', texto: 'Desactivada' }
  if (t.expirado) return { tono: 'neutral', texto: 'Vencida' }
  return { tono: 'moss', texto: 'Activa' }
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
      setTokens(
        await pedirJson(
          '/admin/integraciones/tokens',
          sesion,
          onSesionExpirada,
          'No se pudieron cargar las llaves de acceso.'
        )
      )
      setError('')
    } catch (err) {
      setError(err.message)
    }
  }, [sesion, onSesionExpirada])

  useEffect(() => {
    cargar()
  }, [cargar])

  async function crear(event) {
    event.preventDefault()
    if (!label.trim()) return setError('Escribe un propósito o período para esta llave de acceso.')
    if (!horas || Number(horas) <= 0) return setError('La duración debe ser mayor que cero.')
    setCreando(true)
    setError('')
    try {
      setGenerado(
        await enviarJson(
          'POST',
          '/admin/integraciones/tokens',
          { label: label.trim(), ttl_horas: Number(horas) },
          sesion,
          onSesionExpirada,
          'No se pudo crear la llave de acceso.'
        )
      )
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
      await enviarJson(
        'PATCH',
        `/admin/integraciones/tokens/${id}`,
        { revocado: true },
        sesion,
        onSesionExpirada,
        'No se pudo desactivar la llave de acceso.'
      )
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
      title="Llaves de acceso para soporte técnico"
      icon={KeyRound}
      description="Genera una contraseña temporal para que el equipo de sistemas pueda conectar una plataforma externa de forma segura. Puedes desactivarla cuando quieras."
    >
      <form onSubmit={crear} noValidate className="flex flex-col gap-4 max-w-2xl">
        <Field label="¿Para qué uso o período es esta llave?">
          <Input
            type="text"
            value={label}
            onChange={(e) => setLabel(e.target.value)}
            placeholder="Ej. Kahoot — Período 2026-2"
            disabled={creando}
          />
        </Field>
        <div className="flex flex-col gap-1.5">
          <span className="text-sm font-medium text-ink">Vigencia</span>
          <div className="flex flex-wrap items-center gap-2">
            {TTL_PRESETS.map((preset) => (
              <Chip
                key={preset.horas}
                active={Number(horas) === preset.horas}
                disabled={creando}
                onClick={() => setHoras(preset.horas)}
              >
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
            {creando ? 'Creando...' : 'Crear llave de acceso'}
          </Button>
        </FormFooter>
      </form>

      {generado && (
        <div
          ref={generadoRef}
          className="border border-ochre/40 bg-ochre-50 rounded-lg p-4 flex flex-col gap-3"
          role="status"
        >
          <p className="text-sm font-semibold text-ink">Llave «{generado.label}» lista para enviar a soporte</p>
          <div className="flex flex-wrap items-center gap-2">
            <code className="font-mono text-xs bg-surface border border-line rounded-md px-2.5 py-1.5 break-all">
              {generado.token}
            </code>
            <BotonCopiar
              texto={generado.token}
              etiqueta="Copiar llave"
              etiquetaCopiado="Llave copiada"
              ariaLabel="Copiar llave de acceso"
            />
          </div>
          <Notice tone="warning" icon={AlertTriangle}>
            Cópiala y envíasela ahora a soporte técnico: por seguridad no se volverá a mostrar. Si se pierde, desactiva
            esta llave y crea una nueva.
          </Notice>
          <div>
            <Button variant="secondary" size="sm" onClick={() => setGenerado(null)}>
              Listo, ya la guardé
            </Button>
          </div>
        </div>
      )}

      {!tokens && !error && <Spinner label="Cargando llaves de acceso..." />}
      {tokens && tokens.length === 0 && <EmptyState>Todavía no hay llaves de acceso creadas.</EmptyState>}
      {tokens && tokens.length > 0 && (
        <Table>
          <THead>
            <Th>Uso o período</Th>
            <Th>Creada</Th>
            <Th>Vence</Th>
            <Th>Estado</Th>
            <Th />
          </THead>
          <TBody>
            {tokens.map((t) => {
              const estado = estadoLlave(t)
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
                      <div className="inline-flex flex-wrap items-center justify-end gap-2 max-w-md ml-auto">
                        <span className="text-xs text-ink-muted text-right">
                          ¿Desactivar esta llave? La plataforma externa dejará de enviar resultados.
                        </span>
                        <span className="inline-flex items-center gap-2">
                          <Button variant="danger" size="sm" disabled={revocando} onClick={() => revocar(t.id)}>
                            {revocando ? 'Desactivando...' : 'Sí, desactivar'}
                          </Button>
                          <Button
                            variant="secondary"
                            size="sm"
                            disabled={revocando}
                            onClick={() => setConfirmando(null)}
                          >
                            Cancelar
                          </Button>
                        </span>
                      </div>
                    ) : (
                      <Button variant="ghost" size="sm" onClick={() => setConfirmando(t.id)}>
                        Desactivar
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

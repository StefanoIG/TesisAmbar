import { useEffect, useId, useLayoutEffect, useRef, useState } from 'react'
import { ArrowLeft, Lock, ShieldAlert, ShieldCheck, X } from 'lucide-react'
import { API_BASE, fetchConSesion, mensajeDeError } from '../api.js'
import { animate, DURATION, EASE, prefersReducedMotion, shakeElement, usePresence } from '../motion.js'
import { Button, Field, Notice, PasswordInput } from './ui'

export default function ConfirmarConPasswordModal({
  abierto,
  titulo,
  descripcion,
  tono = 'primary',
  textoConfirmar,
  sesion,
  onSesionExpirada,
  onCancelar,
  onConfirmado,
}) {
  const { mounted } = usePresence(abierto, DURATION.fast)
  const [paso, setPaso] = useState(1)
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [ocupado, setOcupado] = useState(false)
  const [fase, setFase] = useState('')
  const [retryFocusTick, setRetryFocusTick] = useState(0)

  const titleId = useId()
  const scrimRef = useRef(null)
  const cardRef = useRef(null)
  const passwordBlockRef = useRef(null)
  const mountedRef = useRef(false)
  const contenidoRef = useRef({ titulo, descripcion, tono, textoConfirmar })

  if (abierto) {
    contenidoRef.current = { titulo, descripcion, tono, textoConfirmar }
  }

  useEffect(() => {
    mountedRef.current = true
    return () => {
      mountedRef.current = false
    }
  }, [])

  useLayoutEffect(() => {
    if (abierto || !mounted) {
      setPaso(1)
      setPassword('')
      setError('')
      setOcupado(false)
      setFase('')
      setRetryFocusTick(0)
    }
  }, [abierto, mounted])

  useEffect(() => {
    if (!abierto) return undefined
    const onKeyDown = (event) => {
      if (event.key === 'Escape' && !ocupado) {
        onCancelar?.()
      }
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [abierto, ocupado, onCancelar])

  useEffect(() => {
    if (!abierto) return undefined
    const frame = requestAnimationFrame(() => {
      if (paso === 1) {
        cardRef.current?.querySelector('[data-continuar-btn]')?.focus()
      } else if (paso === 2) {
        passwordBlockRef.current?.querySelector('input')?.focus()
      }
    })
    return () => cancelAnimationFrame(frame)
  }, [abierto, paso])

  useEffect(() => {
    if (!abierto || paso !== 2 || ocupado || retryFocusTick === 0) return undefined
    const input = passwordBlockRef.current?.querySelector('input')
    if (input) {
      input.focus()
      input.select()
    }
    return undefined
  }, [retryFocusTick, abierto, paso, ocupado])

  useLayoutEffect(() => {
    if (!mounted || prefersReducedMotion()) return undefined
    const scrim = scrimRef.current
    const card = cardRef.current
    const anims = []

    if (scrim) {
      anims.push(
        animate(scrim, {
          opacity: abierto ? [0, 1] : [1, 0],
          duration: DURATION.fast,
          ease: abierto ? EASE.out : EASE.in,
        })
      )
    }
    if (card) {
      anims.push(
        animate(
          card,
          abierto
            ? { opacity: [0, 1], scale: [0.95, 1], translateY: [10, 0], duration: DURATION.normal, ease: EASE.out }
            : { opacity: [1, 0], scale: [1, 0.96], translateY: [0, 8], duration: DURATION.fast, ease: EASE.in }
        )
      )
    }
    return () => {
      anims.forEach((a) => {
        try {
          a.cancel()
        } catch {
          // ignore
        }
      })
    }
  }, [abierto, mounted])

  if (!mounted) return null

  const display = contenidoRef.current
  const esPeligro = display.tono === 'danger'
  const bloqueado = !abierto || ocupado

  function fallar(mensaje) {
    setError(mensaje)
    setRetryFocusTick((n) => n + 1)
    shakeElement(passwordBlockRef.current, { distance: 5 })
  }

  function avanzarAPaso2() {
    if (bloqueado) return
    setError('')
    setPassword('')
    setPaso(2)
  }

  function volverAPaso1() {
    if (bloqueado) return
    setError('')
    setPassword('')
    setPaso(1)
  }

  async function confirmar(event) {
    event.preventDefault()
    if (bloqueado) return
    if (!password) {
      fallar('Ingresa tu contraseña para continuar.')
      return
    }

    setError('')
    setOcupado(true)
    setFase('verificando')

    try {
      const response = await fetchConSesion(
        `${API_BASE}/auth/verificar-password`,
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ password }),
        },
        sesion?.token,
        onSesionExpirada
      )

      if (!response.ok) {
        const detalle = await mensajeDeError(response, 'La contraseña no es correcta.')
        if (mountedRef.current) {
          setOcupado(false)
          setFase('')
          fallar(detalle)
        }
        return
      }

      if (mountedRef.current) {
        setPassword('')
        setFase('procesando')
      }

      await onConfirmado?.()

      if (mountedRef.current) {
        setPassword('')
        setOcupado(false)
        setFase('')
        onCancelar?.()
      }
    } catch (err) {
      if (mountedRef.current) {
        setOcupado(false)
        setFase('')
        fallar(err?.message || 'No se pudo completar la operación.')
      }
    }
  }

  const EyebrowIcon = paso === 2 ? Lock : esPeligro ? ShieldAlert : ShieldCheck
  const accentBarClass = esPeligro ? 'bg-danger' : 'bg-moss-500'
  const eyebrowClass = esPeligro && paso === 1 ? 'text-danger' : 'text-moss-600'

  return (
    <div
      ref={scrimRef}
      className={`fixed inset-0 z-50 flex items-center justify-center bg-ink/35 px-4 ${abierto ? '' : 'pointer-events-none'}`}
      role="dialog"
      aria-modal="true"
      aria-labelledby={titleId}
      onClick={(event) => {
        if (event.target === event.currentTarget && !bloqueado) {
          onCancelar?.()
        }
      }}
    >
      <div
        ref={cardRef}
        className="w-full max-w-md bg-surface border border-line rounded-lg shadow-float overflow-hidden"
      >
        <div className={`h-1 ${accentBarClass}`} />
        <div className="p-6 flex flex-col gap-4">
          <div className="flex items-start justify-between gap-3">
            <div className="flex flex-col gap-1.5 min-w-0">
              <span className={`inline-flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide ${eyebrowClass}`}>
                <EyebrowIcon size={14} className="shrink-0" />
                {paso === 1 ? 'Paso 1 de 2 · Confirmación' : 'Paso 2 de 2 · Verificación de identidad'}
              </span>
              <div className="flex items-center gap-1.5" aria-hidden="true">
                <span className={`h-1 w-8 rounded-full ${accentBarClass}`} />
                <span className={`h-1 w-8 rounded-full transition-colors ${paso === 2 ? accentBarClass : 'bg-line'}`} />
              </div>
            </div>
            <button
              type="button"
              onClick={() => !bloqueado && onCancelar?.()}
              disabled={bloqueado}
              aria-label="Cerrar"
              className="text-ink-muted hover:text-ink disabled:opacity-40 disabled:cursor-not-allowed rounded-lg p-1 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-moss-300"
            >
              <X size={16} />
            </button>
          </div>

          <div className="flex flex-col gap-1.5">
            <h2 id={titleId} className="font-display text-lg font-medium tracking-tight text-ink leading-snug">
              {display.titulo}
            </h2>
            {paso === 1 ? (
              <p className="text-sm text-ink-muted leading-relaxed">{display.descripcion}</p>
            ) : (
              <p className="text-sm text-ink-muted leading-relaxed">
                Confirma con la contraseña de{' '}
                <span className="font-medium text-ink">@{sesion?.username || 'tu cuenta'}</span>.
              </p>
            )}
          </div>

          {paso === 1 ? (
            <div className="border-t border-line pt-4 flex flex-wrap items-center justify-end gap-2">
              <Button variant="secondary" onClick={onCancelar} disabled={bloqueado}>
                Cancelar
              </Button>
              <Button
                data-continuar-btn
                variant={esPeligro ? 'danger' : 'primary'}
                onClick={avanzarAPaso2}
                disabled={bloqueado}
              >
                Continuar
              </Button>
            </div>
          ) : (
            <form onSubmit={confirmar} noValidate className="flex flex-col gap-4">
              <div ref={passwordBlockRef} className="flex flex-col gap-3">
                <Field label="Tu contraseña actual">
                  <PasswordInput
                    autoComplete="current-password"
                    value={password}
                    onChange={(event) => {
                      setPassword(event.target.value)
                      if (error) setError('')
                    }}
                    placeholder="Ingresa tu contraseña"
                    autoFocus
                    disabled={bloqueado}
                  />
                </Field>
                {error && <Notice tone="danger">{error}</Notice>}
              </div>

              <div className="border-t border-line pt-4 flex flex-wrap items-center justify-between gap-2">
                <Button variant="secondary" onClick={volverAPaso1} disabled={bloqueado}>
                  <ArrowLeft size={14} />
                  Atrás
                </Button>
                <div className="flex flex-wrap items-center gap-2">
                  <Button variant="secondary" onClick={onCancelar} disabled={bloqueado}>
                    Cancelar
                  </Button>
                  <Button type="submit" variant={esPeligro ? 'danger' : 'primary'} disabled={bloqueado}>
                    {ocupado
                      ? fase === 'procesando'
                        ? 'Procesando...'
                        : 'Verificando...'
                      : display.textoConfirmar || 'Confirmar'}
                  </Button>
                </div>
              </div>
            </form>
          )}
        </div>
      </div>
    </div>
  )
}

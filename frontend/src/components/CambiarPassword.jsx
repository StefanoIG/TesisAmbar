import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { KeyRound, LogOut, X } from 'lucide-react'
import { cambiarPassword } from '../api.js'
import { animate, DURATION, EASE, prefersReducedMotion, shakeElement, useEntrance, usePresence } from '../motion.js'
import { Button, Field, Notice, PasswordInput } from './ui'

// Formulario: contraseña actual, nueva y confirmación. onListo() se llama tras cambiarla.
export function FormCambiarPassword({ sesion, onSesionExpirada, onListo, onCancelar }) {
  const [valores, setValores] = useState({ actual: '', nueva: '', confirmar: '' })
  const [error, setError] = useState('')
  const [enviando, setEnviando] = useState(false)
  const formRef = useRef(null)

  const cambiar = (campo) => (event) => setValores((prev) => ({ ...prev, [campo]: event.target.value }))

  function fallar(msg) {
    setError(msg)
    shakeElement(formRef.current, { distance: 5 })
  }

  async function enviar(event) {
    event.preventDefault()
    setError('')
    if (!valores.actual) return fallar('Ingresa tu contraseña actual.')
    if (valores.nueva.length < 6) return fallar('La contraseña nueva debe tener al menos 6 caracteres.')
    if (valores.nueva === valores.actual) return fallar('La contraseña nueva debe ser distinta de la actual.')
    if (valores.nueva !== valores.confirmar) return fallar('Las contraseñas nuevas no coinciden.')
    setEnviando(true)
    try {
      await cambiarPassword(sesion.token, valores.actual, valores.nueva, onSesionExpirada)
      onListo()
    } catch (err) {
      fallar(err.message)
      setEnviando(false)
    }
  }

  return (
    <form ref={formRef} onSubmit={enviar} noValidate className="flex flex-col gap-4">
      <Field label="Contraseña actual">
        <PasswordInput autoComplete="current-password" value={valores.actual} onChange={cambiar('actual')} autoFocus />
      </Field>
      <Field label="Contraseña nueva" help="Mínimo 6 caracteres y distinta de la actual.">
        <PasswordInput autoComplete="new-password" value={valores.nueva} onChange={cambiar('nueva')} />
      </Field>
      <Field label="Confirmar contraseña nueva">
        <PasswordInput autoComplete="new-password" value={valores.confirmar} onChange={cambiar('confirmar')} />
      </Field>
      {error && <Notice tone="danger">{error}</Notice>}
      <div className="flex gap-2">
        <Button type="submit" size="lg" full={!onCancelar} disabled={enviando}>
          {enviando ? 'Guardando...' : 'Cambiar contraseña'}
        </Button>
        {onCancelar && (
          <Button variant="secondary" size="lg" onClick={onCancelar} disabled={enviando}>
            Cancelar
          </Button>
        )}
      </div>
    </form>
  )
}

// Pantalla completa obligatoria mientras debe_cambiar_password sea true.
export function PasswordForzada({ sesion, onSesionExpirada, onListo, onLogout }) {
  const cardRef = useRef(null)
  useEntrance(cardRef, { y: 14, duration: DURATION.normal, ease: EASE.out }, [])

  return (
    <div className="min-h-screen bg-paper flex flex-col items-center justify-center px-5 py-10">
      <div ref={cardRef} className="w-full max-w-sm flex flex-col gap-5">
        <div className="text-center">
          <p className="text-xs font-medium text-clay-600 uppercase tracking-wide mb-1.5">Primer ingreso</p>
          <h1 className="font-display text-2xl font-medium tracking-tight">Cambia tu contraseña temporal</h1>
          <p className="text-sm text-ink-muted mt-2">
            Tu cuenta se creó con una contraseña temporal. Elige una nueva para continuar.
          </p>
        </div>
        <div className="bg-surface border border-line rounded-lg p-6">
          <FormCambiarPassword sesion={sesion} onSesionExpirada={onSesionExpirada} onListo={onListo} />
        </div>
        <button
          type="button"
          onClick={onLogout}
          className="self-center inline-flex items-center gap-1.5 text-sm text-ink-muted hover:text-ink rounded-lg focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-moss-300"
        >
          <LogOut size={14} />
          Cerrar sesión
        </button>
      </div>
    </div>
  )
}

// Panel superpuesto (desde la barra lateral) para cambiar la contraseña voluntariamente.
export function PanelCambiarPassword({ abierto = true, sesion, onSesionExpirada, onCerrar }) {
  const { mounted } = usePresence(abierto, DURATION.fast)
  const [listo, setListo] = useState(false)
  const scrimRef = useRef(null)
  const cardRef = useRef(null)

  useEffect(() => {
    if (abierto) setListo(false)
  }, [abierto])

  useEffect(() => {
    if (!abierto) return undefined
    const onKeyDown = (event) => {
      if (event.key === 'Escape') onCerrar()
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [abierto, onCerrar])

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
        animate(card, abierto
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

  return (
    <div
      ref={scrimRef}
      className="fixed inset-0 z-40 flex items-center justify-center bg-ink/30 px-4"
      role="dialog"
      aria-modal="true"
      aria-label="Cambiar contraseña"
      onClick={(event) => {
        if (event.target === event.currentTarget) onCerrar()
      }}
    >
      <div ref={cardRef} className="w-full max-w-sm bg-surface border border-line rounded-lg shadow-float p-6 flex flex-col gap-4">
        <div className="flex items-start justify-between gap-3">
          <h2 className="text-base font-semibold text-ink flex items-center gap-2">
            <KeyRound size={16} className="text-moss-500" />
            Cambiar contraseña
          </h2>
          <button
            type="button"
            onClick={onCerrar}
            aria-label="Cerrar"
            className="text-ink-muted hover:text-ink rounded-lg p-1 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-moss-300"
          >
            <X size={16} />
          </button>
        </div>
        {listo ? (
          <>
            <Notice tone="success">Tu contraseña se actualizó.</Notice>
            <Button onClick={onCerrar}>Listo</Button>
          </>
        ) : (
          <FormCambiarPassword sesion={sesion} onSesionExpirada={onSesionExpirada} onListo={() => setListo(true)} onCancelar={onCerrar} />
        )}
      </div>
    </div>
  )
}

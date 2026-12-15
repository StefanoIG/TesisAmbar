import { Children, cloneElement, isValidElement, useId, useLayoutEffect, useRef, useState } from 'react'
import { Eye, EyeOff } from 'lucide-react'
import { animate, DURATION, EASE, prefersReducedMotion, shakeElement, utils } from '../../motion.js'
import Switch from './Switch.jsx'

const CONTROL_BASE =
  'bg-surface text-ink border border-line-strong rounded-lg px-3 py-2 text-sm transition-colors ' +
  'hover:border-ink-faint focus:outline-none focus:border-moss-500 focus-visible:ring-2 focus-visible:ring-moss-300 ' +
  'disabled:opacity-60 disabled:cursor-not-allowed'

export function Input({ fullWidth = true, className = '', ...props }) {
  return <input className={`${fullWidth ? 'w-full' : 'w-auto'} ${CONTROL_BASE} ${className}`} {...props} />
}

export function PasswordInput({ className = '', ...props }) {
  const [visible, setVisible] = useState(false)
  return (
    <div className="relative">
      <input
        {...props}
        type={visible ? 'text' : 'password'}
        className={`w-full ${CONTROL_BASE} pr-10 ${className}`}
      />
      <button
        type="button"
        onClick={() => setVisible((v) => !v)}
        aria-label={visible ? 'Ocultar contraseña' : 'Mostrar contraseña'}
        className="absolute right-2.5 top-1/2 -translate-y-1/2 p-1 text-ink-muted hover:text-ink rounded-md focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-moss-300"
      >
        {visible ? <EyeOff size={16} /> : <Eye size={16} />}
      </button>
    </div>
  )
}

export function Select({ fullWidth = true, className = '', children, ...props }) {
  return (
    <select className={`${fullWidth ? 'w-full' : 'w-auto'} ${CONTROL_BASE} ${className}`} {...props}>
      {children}
    </select>
  )
}

export function Textarea({ className = '', ...props }) {
  return <textarea className={`w-full ${CONTROL_BASE} min-h-20 resize-y ${className}`} {...props} />
}

function esControlDeFormulario(elemento) {
  if (!isValidElement(elemento)) return false
  if (typeof elemento.type === 'string') {
    return /^(input|select|textarea)$/.test(elemento.type)
  }
  return (
    elemento.type === Input ||
    elemento.type === PasswordInput ||
    elemento.type === Select ||
    elemento.type === Textarea
  )
}

// Label + control + ayuda/error. Solo clona id / aria-invalid sobre controles reales de formulario.
export function Field({ label, help, error, children, className = '', size = 'md' }) {
  const generatedId = useId()
  const only = Children.count(children) === 1 ? Children.only(children) : null
  const esControl = esControlDeFormulario(only)
  const controlId = esControl ? only.props.id || generatedId : undefined
  const control = esControl
    ? cloneElement(only, {
        ...(only.props.id ? {} : { id: generatedId }),
        ...(error ? { 'aria-invalid': true } : {}),
      })
    : children

  return (
    <div className={`flex flex-col gap-1.5 ${className}`}>
      {controlId ? (
        <label htmlFor={controlId} className={`font-medium text-ink ${size === 'sm' ? 'text-xs text-ink-muted' : 'text-sm'}`}>
          {label}
        </label>
      ) : (
        <span className={`font-medium text-ink ${size === 'sm' ? 'text-xs text-ink-muted' : 'text-sm'}`}>
          {label}
        </span>
      )}
      {control}
      {help && !error && <p className="text-xs text-ink-muted">{help}</p>}
      {error && <p className="text-xs text-danger">{error}</p>}
    </div>
  )
}

// Pie de formulario unificado: separador sutil y acciones alineadas a la derecha.
export function FormFooter({ children, className = '' }) {
  return (
    <div className={`border-t border-line pt-4 mt-1 flex flex-wrap items-center justify-end gap-2.5 ${className}`}>
      {children}
    </div>
  )
}

// Fila consistente para interruptores booleanos dentro de formularios.
export function ToggleRow({ label, help, checked, onChange, disabled = false, className = '' }) {
  return (
    <div className={`flex items-center justify-between gap-4 rounded-lg border border-line bg-paper/60 px-4 py-3 ${className}`}>
      <div className="min-w-0">
        <p className="text-sm font-medium text-ink">{label}</p>
        {help && <p className="text-xs text-ink-muted mt-0.5">{help}</p>}
      </div>
      <Switch checked={checked} onChange={onChange} disabled={disabled} label={label} />
    </div>
  )
}

// Selector tipo chip (toggle) para listas de temas / errores / duraciones.
export function Chip({ active, className = '', children, ...props }) {
  return (
    <button
      type="button"
      aria-pressed={!!active}
      className={`rounded-md border px-3 py-1.5 text-xs font-medium transition-[color,background-color,border-color,transform] duration-150 active:scale-[0.97] disabled:active:scale-100 disabled:opacity-50 disabled:cursor-not-allowed focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-moss-300 focus-visible:ring-offset-2 focus-visible:ring-offset-paper ${
        active
          ? 'bg-moss-500 text-white border-moss-500'
          : 'bg-surface text-ink-muted border-line-strong hover:border-moss-400 hover:text-moss-700'
      } ${className}`}
      {...props}
    >
      {children}
    </button>
  )
}

// Mensaje inline de resultado (éxito / error / aviso).
export function Notice({ tone = 'info', icon: Icon, children, className = '' }) {
  const ref = useRef(null)
  const tones = {
    success: 'bg-moss-50 border-moss-200 text-moss-800',
    danger: 'bg-danger-50 border-danger/30 text-danger-700',
    warning: 'bg-ochre-50 border-ochre/40 text-ochre-700',
    info: 'bg-paper border-line text-ink',
  }
  const role = tone === 'danger' ? 'alert' : tone === 'success' ? 'status' : undefined

  useLayoutEffect(() => {
    const el = ref.current
    if (!el || prefersReducedMotion()) return undefined
    const enterAnim = animate(el, {
      opacity: [0, 1],
      translateY: [-6, 0],
      duration: DURATION.fast,
      ease: EASE.out,
      onComplete: utils.cleanInlineStyles,
    })
    let shakeAnim = null
    if (tone === 'danger') {
      shakeAnim = shakeElement(el, { distance: 4, duration: 320 })
    }
    return () => {
      try {
        enterAnim.revert()
        shakeAnim?.revert()
      } catch {
        // ignore
      }
    }
  }, [tone])

  return (
    <div ref={ref} role={role} className={`flex items-start gap-2 border rounded-lg px-3.5 py-2.5 text-sm ${tones[tone]} ${className}`}>
      {Icon && <Icon size={16} className="shrink-0 mt-0.5" />}
      <div className="min-w-0 flex-1">{children}</div>
    </div>
  )
}

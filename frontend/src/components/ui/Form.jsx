import { Children, cloneElement, isValidElement, useId } from 'react'

const CONTROL =
  'w-full bg-surface text-ink border border-line-strong rounded-lg px-3 py-2 text-sm transition-colors ' +
  'hover:border-ink-faint focus:outline-none focus:border-moss-500 focus-visible:ring-2 focus-visible:ring-moss-300 ' +
  'disabled:opacity-60 disabled:cursor-not-allowed'

export function Input({ className = '', ...props }) {
  return <input className={`${CONTROL} ${className}`} {...props} />
}

export function Select({ className = '', children, ...props }) {
  return (
    <select className={`${CONTROL} ${className}`} {...props}>
      {children}
    </select>
  )
}

export function Textarea({ className = '', ...props }) {
  return <textarea className={`${CONTROL} min-h-20 resize-y ${className}`} {...props} />
}

// Label + control + ayuda/error. Si el hijo es un único control sin id, se le asigna uno para enlazar el label.
export function Field({ label, help, error, children, className = '', size = 'md' }) {
  const generatedId = useId()
  const only = Children.count(children) === 1 ? Children.only(children) : null
  const controlId = isValidElement(only) && only.props.id ? only.props.id : generatedId
  const control =
    isValidElement(only) && typeof only.type !== 'string' && !only.props.id
      ? cloneElement(only, { id: generatedId })
      : isValidElement(only) && typeof only.type === 'string' && !only.props.id && /^(input|select|textarea)$/.test(only.type)
        ? cloneElement(only, { id: generatedId })
        : children

  return (
    <div className={`flex flex-col gap-1.5 ${className}`}>
      <label htmlFor={controlId} className={`font-medium text-ink ${size === 'sm' ? 'text-xs text-ink-muted' : 'text-sm'}`}>
        {label}
      </label>
      {control}
      {help && !error && <p className="text-xs text-ink-muted">{help}</p>}
      {error && <p className="text-xs text-danger">{error}</p>}
    </div>
  )
}

// Selector tipo chip (toggle) para listas de temas / errores / duraciones.
export function Chip({ active, className = '', children, ...props }) {
  return (
    <button
      type="button"
      aria-pressed={!!active}
      className={`rounded-md border px-3 py-1.5 text-xs font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-moss-300 focus-visible:ring-offset-2 focus-visible:ring-offset-paper ${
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
  const tones = {
    success: 'bg-moss-50 border-moss-200 text-moss-800',
    danger: 'bg-danger-50 border-danger/30 text-danger-700',
    warning: 'bg-ochre-50 border-ochre/40 text-ochre-700',
    info: 'bg-paper border-line text-ink',
  }
  return (
    <div role={tone === 'danger' ? 'alert' : undefined} className={`flex items-start gap-2 border rounded-lg px-3.5 py-2.5 text-sm ${tones[tone]} ${className}`}>
      {Icon && <Icon size={16} className="shrink-0 mt-0.5" />}
      <div className="min-w-0 flex-1">{children}</div>
    </div>
  )
}

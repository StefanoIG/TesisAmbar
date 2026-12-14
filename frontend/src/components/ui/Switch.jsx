import { FOCUS_RING } from './Button.jsx'

// Interruptor accesible (role="switch"). `label` se usa como nombre accesible.
export default function Switch({ checked, onChange, label, disabled = false, className = '' }) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={!!checked}
      aria-label={label}
      disabled={disabled}
      onClick={() => onChange(!checked)}
      className={`relative inline-flex h-6 w-11 shrink-0 items-center rounded-full border transition-colors disabled:opacity-50 disabled:cursor-not-allowed ${FOCUS_RING} ${
        checked ? 'bg-moss-500 border-moss-500' : 'bg-line border-line-strong'
      } ${className}`}
    >
      <span
        aria-hidden="true"
        className={`inline-block h-4 w-4 rounded-full bg-white border border-line-strong transition-transform ${
          checked ? 'translate-x-6' : 'translate-x-1'
        }`}
      />
    </button>
  )
}

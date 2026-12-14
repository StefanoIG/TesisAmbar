import { Search, X } from 'lucide-react'

export default function SearchInput({
  value,
  onChange,
  placeholder = 'Buscar...',
  ariaLabel = 'Buscar',
  disabled = false,
  className = '',
}) {
  return (
    <div
      className={`bg-surface border border-line-strong rounded-lg px-3 py-2 flex items-center gap-2 transition-colors hover:border-ink-faint focus-within:border-moss-500 focus-within:ring-2 focus-within:ring-moss-300/60 ${className}`}
    >
      <Search size={15} className="text-ink-faint shrink-0" aria-hidden="true" />
      <input
        type="text"
        aria-label={ariaLabel}
        value={value}
        disabled={disabled}
        onChange={(event) => onChange(event.target.value)}
        placeholder={placeholder}
        className="w-full text-sm text-ink bg-transparent focus:outline-none placeholder:text-ink-faint disabled:opacity-60"
      />
      {value && !disabled && (
        <button
          type="button"
          onClick={() => onChange('')}
          aria-label="Limpiar búsqueda"
          className="p-0.5 text-ink-faint hover:text-ink rounded transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-moss-300"
        >
          <X size={14} />
        </button>
      )}
    </div>
  )
}

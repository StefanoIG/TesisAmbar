export default function SubNav({ secciones, activa, onChange }) {
  return (
    <div role="tablist" className="flex flex-wrap gap-x-6 gap-y-1 border-b border-line">
      {secciones.map((seccion) => {
        const isActive = activa === seccion.id
        return (
          <button
            key={seccion.id}
            type="button"
            role="tab"
            aria-selected={isActive}
            onClick={() => onChange(seccion.id)}
            className={`pb-2.5 pt-1 text-sm font-medium border-b-2 -mb-px transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-moss-300 focus-visible:ring-offset-2 focus-visible:ring-offset-paper rounded-sm ${
              isActive
                ? 'border-clay-500 text-ink'
                : 'border-transparent text-ink-muted hover:text-ink hover:border-line-strong'
            }`}
          >
            {seccion.label}
          </button>
        )
      })}
    </div>
  )
}

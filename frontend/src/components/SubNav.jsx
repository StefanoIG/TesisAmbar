export default function SubNav({ secciones, activa, onChange }) {
  return (
    <div className="flex flex-wrap gap-1.5 border-b border-slate-200 pb-3">
      {secciones.map((seccion) => {
        const Icon = seccion.icon
        const isActive = activa === seccion.id
        return (
          <button
            key={seccion.id}
            type="button"
            onClick={() => onChange(seccion.id)}
            className={`flex items-center gap-1.5 rounded-full px-3.5 py-1.5 text-sm font-medium transition-colors ${
              isActive
                ? 'bg-brand-700 text-white'
                : 'bg-slate-100 text-slate-600 hover:bg-slate-200'
            }`}
          >
            {Icon && <Icon size={14} />}
            {seccion.label}
          </button>
        )
      })}
    </div>
  )
}

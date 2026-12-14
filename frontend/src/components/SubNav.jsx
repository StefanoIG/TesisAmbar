export default function SubNav({ secciones, activa, onChange }) {
  return (
    <div className="flex flex-wrap gap-5 border-b border-stone-200">
      {secciones.map((seccion) => {
        const isActive = activa === seccion.id
        return (
          <button
            key={seccion.id}
            type="button"
            onClick={() => onChange(seccion.id)}
            className={`pb-2.5 text-sm font-medium border-b-2 -mb-px transition-colors ${
              isActive
                ? 'border-brand-700 text-brand-700'
                : 'border-transparent text-stone-500 hover:text-stone-800'
            }`}
          >
            {seccion.label}
          </button>
        )
      })}
    </div>
  )
}

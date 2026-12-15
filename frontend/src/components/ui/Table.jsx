import { forwardRef } from 'react'

// Tabla editorial: sin cebra ni sombras, solo líneas finas y encabezado en caption.
export function Table({ children, className = '' }) {
  return (
    <div className={`overflow-x-auto border border-line rounded-lg ${className}`}>
      <table className="w-full text-sm">{children}</table>
    </div>
  )
}

export function THead({ children }) {
  return (
    <thead>
      <tr className="text-left text-xs font-medium text-ink-muted uppercase tracking-wide bg-paper border-b border-line">
        {children}
      </tr>
    </thead>
  )
}

export function Th({ children, align = 'left', className = '' }) {
  return <th className={`px-4 py-2.5 font-medium ${align === 'right' ? 'text-right' : ''} ${className}`}>{children}</th>
}

export const TBody = forwardRef(function TBody({ children, className = '', ...props }, ref) {
  return (
    <tbody ref={ref} className={`divide-y divide-line ${className}`} {...props}>
      {children}
    </tbody>
  )
})

export function Tr({ children, tone, className = '', ...props }) {
  return (
    <tr
      className={`hover:bg-paper/70 transition-colors ${tone === 'danger' ? 'bg-danger-50/50' : ''} ${className}`}
      {...props}
    >
      {children}
    </tr>
  )
}

export function Td({ children, align = 'left', numeric = false, className = '' }) {
  return (
    <td className={`px-4 py-2.5 text-ink ${align === 'right' ? 'text-right' : ''} ${numeric ? 'tnum' : ''} ${className}`}>
      {children}
    </td>
  )
}

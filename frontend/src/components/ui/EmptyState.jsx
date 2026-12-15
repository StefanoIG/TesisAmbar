export default function EmptyState({ icon: Icon, title, children, action, className = '' }) {
  return (
    <div className={`flex flex-col items-center text-center gap-1.5 border border-dashed border-line-strong rounded-lg px-6 py-8 ${className}`}>
      {Icon && <Icon size={20} className="text-ink-faint mb-1" />}
      {title && <p className="text-sm font-medium text-ink">{title}</p>}
      {children && <p className="text-sm text-ink-muted max-w-sm">{children}</p>}
      {action && <div className="mt-2">{action}</div>}
    </div>
  )
}

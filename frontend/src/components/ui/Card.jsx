export default function Card({ title, description, actions, icon: Icon, children, className = '', bodyClassName = 'p-6' }) {
  const hasHeader = title || description || actions
  return (
    <section className={`bg-surface border border-line rounded-lg ${className}`}>
      {hasHeader && (
        <header className="flex flex-wrap items-start justify-between gap-3 px-6 pt-6">
          <div className="min-w-0">
            {title && (
              <h3 className="text-base font-semibold text-ink flex items-center gap-2">
                {Icon && <Icon size={16} className="text-moss-500 shrink-0" />}
                {title}
              </h3>
            )}
            {description && <p className="text-sm text-ink-muted mt-1 max-w-prose">{description}</p>}
          </div>
          {actions && <div className="flex items-center gap-2 shrink-0">{actions}</div>}
        </header>
      )}
      <div className={`${bodyClassName} ${hasHeader ? 'pt-5' : ''} flex flex-col gap-6`}>{children}</div>
    </section>
  )
}

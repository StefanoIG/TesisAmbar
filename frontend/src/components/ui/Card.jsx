export default function Card({
  title,
  description,
  actions,
  icon: Icon,
  children,
  className = '',
  bodyClassName = '',
}) {
  const hasHeader = title || description || actions
  const hasPaddingOverride = /\b(p|px|py|pt|pb|pl|pr)-/.test(bodyClassName)
  const hasGapOverride = /\bgap-/.test(bodyClassName)
  const defaultPadding = hasPaddingOverride ? '' : 'px-6 py-5'
  const defaultGap = hasGapOverride ? '' : 'gap-5'

  return (
    <section className={`bg-surface border border-line rounded-lg ${className}`}>
      {hasHeader && (
        <header className="flex flex-wrap items-start justify-between gap-3 px-6 py-4 border-b border-line bg-paper/40 rounded-t-lg">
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
      <div className={`flex flex-col ${defaultPadding} ${defaultGap} ${bodyClassName}`}>{children}</div>
    </section>
  )
}

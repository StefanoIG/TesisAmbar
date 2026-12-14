export default function PageHeader({ eyebrow, title, description, actions }) {
  return (
    <header className="flex flex-wrap items-end justify-between gap-4">
      <div className="min-w-0">
        {eyebrow && <p className="text-xs font-medium text-clay-600 uppercase tracking-wide mb-1.5">{eyebrow}</p>}
        <h1 className="font-display text-2xl md:text-3xl font-medium text-ink tracking-tight">{title}</h1>
        {description && <p className="text-sm text-ink-muted mt-2 max-w-prose">{description}</p>}
      </div>
      {actions && <div className="flex items-center gap-2">{actions}</div>}
    </header>
  )
}

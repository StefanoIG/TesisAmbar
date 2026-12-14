import { ArrowLeft } from 'lucide-react'
import Button from './Button.jsx'

export default function SubViewHeader({
  backLabel = 'Volver',
  onBack,
  title,
  subtitle,
  badges,
  actions,
  className = '',
}) {
  return (
    <div className={`flex flex-col gap-3 ${className}`}>
      {onBack && (
        <div>
          <Button variant="ghost" size="sm" onClick={onBack} className="-ml-2">
            <ArrowLeft size={15} />
            {backLabel}
          </Button>
        </div>
      )}
      {(title || subtitle || badges || actions) && (
        <header className="flex flex-wrap items-start justify-between gap-4">
          <div className="min-w-0 flex-1">
            {(title || badges) && (
              <div className="flex flex-wrap items-center gap-2.5">
                {title && (
                  <h2 className="font-display text-xl sm:text-2xl font-semibold text-ink tracking-tight">{title}</h2>
                )}
                {badges}
              </div>
            )}
            {subtitle && <p className="text-sm text-ink-muted mt-1 max-w-prose">{subtitle}</p>}
          </div>
          {actions && <div className="flex flex-wrap items-center gap-2.5 shrink-0">{actions}</div>}
        </header>
      )}
    </div>
  )
}

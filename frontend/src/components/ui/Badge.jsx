const TONES = {
  neutral: 'bg-paper text-ink-muted border-line',
  moss: 'bg-moss-50 text-moss-700 border-moss-200',
  clay: 'bg-clay-50 text-clay-700 border-clay-200',
  danger: 'bg-danger-50 text-danger-700 border-danger/30',
  warning: 'bg-ochre-50 text-ochre-700 border-ochre/40',
}

export default function Badge({ tone = 'neutral', children, className = '' }) {
  return (
    <span className={`inline-flex items-center gap-1 rounded-md border px-2 py-0.5 text-xs font-medium ${TONES[tone]} ${className}`}>
      {children}
    </span>
  )
}

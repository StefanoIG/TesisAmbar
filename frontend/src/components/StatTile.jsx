// delta: número opcional (positivo = moss, negativo = danger). Se muestra con signo.
export default function StatTile({ label, value, delta }) {
  const hasDelta = typeof delta === 'number' && !Number.isNaN(delta)
  return (
    <div className="bg-surface border border-line rounded-lg p-4 flex flex-col gap-2">
      <span className="text-xs font-medium text-ink-muted uppercase tracking-wide">{label}</span>
      <div className="flex items-baseline gap-2">
        <span className="font-display text-3xl font-medium text-ink leading-none tnum">{value}</span>
        {hasDelta && (
          <span className={`text-xs font-medium tnum ${delta >= 0 ? 'text-moss-600' : 'text-danger'}`}>
            {delta > 0 ? '+' : ''}
            {delta}
          </span>
        )}
      </div>
    </div>
  )
}

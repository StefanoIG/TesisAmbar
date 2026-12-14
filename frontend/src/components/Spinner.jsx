export default function Spinner({ label, size = 'sm', className = '' }) {
  const dimension = size === 'sm' ? 'w-4 h-4 border-2' : 'w-7 h-7 border-[3px]'
  return (
    <div role="status" className={`flex items-center gap-2 text-ink-muted text-sm ${className}`}>
      <div className={`${dimension} border-line-strong border-t-moss-500 rounded-full animate-spin shrink-0`} />
      {label && <span>{label}</span>}
    </div>
  )
}

export default function Spinner({ label, size = 'sm', className = '' }) {
  const dimension = size === 'sm' ? 'w-4 h-4 border-2' : 'w-7 h-7 border-[3px]'
  return (
    <div className={`flex items-center gap-2 text-slate-500 text-sm ${className}`}>
      <div className={`${dimension} border-slate-200 border-t-brand-500 rounded-full animate-spin shrink-0`} />
      {label && <span>{label}</span>}
    </div>
  )
}

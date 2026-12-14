export default function StatTile({ label, value, icon: Icon }) {
  return (
    <div className="bg-white border border-stone-200 rounded-lg p-4 flex flex-col gap-1.5">
      <div className="flex items-center justify-between">
        <span className="text-xs font-semibold text-stone-500 uppercase tracking-wide">{label}</span>
        {Icon && <Icon size={15} className="text-stone-400 shrink-0" />}
      </div>
      <span className="text-2xl font-bold text-stone-800 leading-none">{value}</span>
    </div>
  )
}

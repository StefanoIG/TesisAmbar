export default function StatTile({ label, value }) {
  return (
    <div className="bg-white border border-stone-200 rounded-lg p-4 flex flex-col gap-1.5">
      <span className="text-xs font-semibold text-stone-500 uppercase tracking-wide">{label}</span>
      <span className="text-2xl font-bold text-stone-800 leading-none">{value}</span>
    </div>
  )
}

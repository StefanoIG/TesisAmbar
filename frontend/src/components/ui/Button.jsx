export const FOCUS_RING =
  'focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-moss-300 focus-visible:ring-offset-2 focus-visible:ring-offset-paper'

const VARIANTS = {
  primary: 'bg-moss-500 text-white border border-moss-500 hover:bg-moss-600 hover:border-moss-600',
  secondary: 'bg-surface text-ink border border-line-strong hover:bg-paper hover:border-ink-faint',
  ghost: 'bg-transparent text-ink-muted border border-transparent hover:bg-moss-50 hover:text-moss-700',
  danger: 'bg-danger text-white border border-danger hover:bg-danger-700 hover:border-danger-700',
}

const SIZES = {
  sm: 'px-3 py-1.5 text-xs',
  md: 'px-4 py-2 text-sm',
  lg: 'px-5 py-2.5 text-sm',
}

export default function Button({
  variant = 'primary',
  size = 'md',
  type = 'button',
  full = false,
  className = '',
  children,
  ...props
}) {
  return (
    <button
      type={type}
      className={`inline-flex items-center justify-center gap-1.5 rounded-lg font-medium transition-[color,background-color,border-color,transform] duration-150 active:scale-[0.98] disabled:active:scale-100 disabled:opacity-50 disabled:cursor-not-allowed ${FOCUS_RING} ${VARIANTS[variant]} ${SIZES[size]} ${full ? 'w-full' : ''} ${className}`}
      {...props}
    >
      {children}
    </button>
  )
}

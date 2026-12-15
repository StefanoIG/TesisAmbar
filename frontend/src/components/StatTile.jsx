import { useLayoutEffect, useRef } from 'react'
import { animateCountUp, popElement, prefersReducedMotion } from '../motion.js'

// delta: número opcional (positivo = moss, negativo = danger). Se muestra con signo.
export default function StatTile({ label, value, delta, className = '' }) {
  const hasDelta = typeof delta === 'number' && !Number.isNaN(delta)
  const valueRef = useRef(null)
  const deltaRef = useRef(null)

  useLayoutEffect(() => {
    const el = valueRef.current
    if (!el) return undefined
    const display = value == null ? '' : String(value)
    if (prefersReducedMotion()) {
      el.textContent = display
      return undefined
    }
    const anim = animateCountUp(el, value)
    if (!anim) {
      el.textContent = display
      return undefined
    }
    return () => {
      try {
        anim.cancel()
      } catch {
        // ignore
      }
    }
  }, [value])

  useLayoutEffect(() => {
    if (!hasDelta || !deltaRef.current) return undefined
    const anim = popElement(deltaRef.current, { fromScale: 0.75, withOpacity: true })
    return () => {
      try {
        anim?.revert()
      } catch {
        // ignore
      }
    }
  }, [hasDelta, delta])

  return (
    <div data-kpi-tile="" className={`bg-surface border border-line rounded-lg p-4 flex flex-col gap-2 ${className}`}>
      <span className="text-xs font-medium text-ink-muted uppercase tracking-wide">{label}</span>
      <div className="flex items-baseline gap-2">
        <span ref={valueRef} className="font-display text-3xl font-medium text-ink leading-none tnum">
          {value}
        </span>
        {hasDelta && (
          <span
            ref={deltaRef}
            className={`text-xs font-medium tnum ${delta >= 0 ? 'text-moss-600' : 'text-danger'}`}
          >
            {delta > 0 ? '+' : ''}
            {delta}
          </span>
        )}
      </div>
    </div>
  )
}

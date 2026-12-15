import { useEffect, useLayoutEffect, useRef } from 'react'
import { animate, DURATION, EASE, prefersReducedMotion, useEntrance, utils } from '../motion.js'

const BADGE_TONES = {
  neutral: 'bg-paper text-ink-muted border-line',
  moss: 'bg-moss-50 text-moss-700 border-moss-200',
  clay: 'bg-clay-50 text-clay-700 border-clay-200',
  warning: 'bg-ochre-50 text-ochre-700 border-ochre/40',
  danger: 'bg-danger-50 text-danger-700 border-danger/30',
}

export function SubNavPanel({ children, className = 'flex flex-col gap-6', ...props }) {
  const ref = useRef(null)
  useEntrance(ref, { y: 8, duration: DURATION.fast, ease: EASE.out }, [])
  return (
    <div ref={ref} role="tabpanel" className={className} {...props}>
      {children}
    </div>
  )
}

export default function SubNav({ secciones, activa, onChange }) {
  const containerRef = useRef(null)
  const indicatorRef = useRef(null)
  const btnRefs = useRef({})
  const hasMountedRef = useRef(false)
  const activaRef = useRef(activa)
  const prevActivaRef = useRef(activa)
  const lastTargetRef = useRef(null)
  const animRef = useRef(null)

  activaRef.current = activa

  useLayoutEffect(() => {
    const indicator = indicatorRef.current
    const activeBtn = btnRefs.current[activa]
    const container = containerRef.current
    if (!indicator || !activeBtn || !container) return

    const left = activeBtn.offsetLeft
    const width = activeBtn.offsetWidth
    const top = activeBtn.offsetTop + activeBtn.offsetHeight - 2
    const nextPos = { left, top, width }

    const isInitial = !hasMountedRef.current
    const activaChanged = prevActivaRef.current !== activa
    const prevTarget = lastTargetRef.current
    const sameGeometry =
      prevTarget !== null &&
      prevTarget.left === left &&
      prevTarget.top === top &&
      prevTarget.width === width

    hasMountedRef.current = true
    prevActivaRef.current = activa

    if (isInitial || prefersReducedMotion()) {
      try {
        animRef.current?.cancel()
      } catch {
        // ignore
      }
      animRef.current = null
      lastTargetRef.current = nextPos
      utils.set(indicator, {
        translateX: left,
        translateY: top,
        width,
        opacity: 1,
      })
      return
    }

    if (!activaChanged) {
      if (sameGeometry) return
      try {
        animRef.current?.cancel()
      } catch {
        // ignore
      }
      animRef.current = null
      lastTargetRef.current = nextPos
      utils.set(indicator, {
        translateX: left,
        translateY: top,
        width,
        opacity: 1,
      })
      return
    }

    try {
      animRef.current?.cancel()
    } catch {
      // ignore
    }
    lastTargetRef.current = nextPos
    animRef.current = animate(indicator, {
      translateX: left,
      translateY: top,
      width,
      opacity: 1,
      duration: DURATION.fast,
      ease: EASE.out,
    })
  }, [activa, secciones])

  useEffect(() => {
    const syncPosition = () => {
      const indicator = indicatorRef.current
      const activeBtn = btnRefs.current[activaRef.current]
      if (!indicator || !activeBtn) return
      const left = activeBtn.offsetLeft
      const width = activeBtn.offsetWidth
      const top = activeBtn.offsetTop + activeBtn.offsetHeight - 2
      try {
        animRef.current?.cancel()
      } catch {
        // ignore
      }
      animRef.current = null
      lastTargetRef.current = { left, top, width }
      utils.set(indicator, {
        translateX: left,
        translateY: top,
        width,
        opacity: 1,
      })
    }

    let lastBox = null
    window.addEventListener('resize', syncPosition)
    let ro = null
    if (typeof ResizeObserver !== 'undefined' && containerRef.current) {
      ro = new ResizeObserver((entries) => {
        const entry = entries[0]
        if (!entry) return
        const { width, height } = entry.contentRect
        if (!lastBox) {
          lastBox = { width, height }
          return
        }
        if (lastBox.width === width && lastBox.height === height) return
        lastBox = { width, height }
        syncPosition()
      })
      ro.observe(containerRef.current)
    }
    return () => {
      window.removeEventListener('resize', syncPosition)
      ro?.disconnect()
      try {
        animRef.current?.cancel()
      } catch {
        // ignore
      }
      animRef.current = null
    }
  }, [])

  return (
    <div ref={containerRef} role="tablist" className="relative flex flex-wrap gap-x-6 gap-y-1 border-b border-line">
      <span
        ref={indicatorRef}
        aria-hidden="true"
        className="pointer-events-none absolute left-0 top-0 h-0.5 bg-clay-500 rounded-full"
        style={{ opacity: 0, width: 0 }}
      />
      {secciones.map((seccion) => {
        const isActive = activa === seccion.id
        const hasBadge = seccion.badge !== undefined && seccion.badge !== null && seccion.badge !== ''
        const badgeToneClass = BADGE_TONES[seccion.badgeTone || 'neutral'] || BADGE_TONES.neutral
        return (
          <button
            key={seccion.id}
            ref={(el) => {
              if (el) btnRefs.current[seccion.id] = el
              else delete btnRefs.current[seccion.id]
            }}
            type="button"
            role="tab"
            aria-selected={isActive}
            onClick={() => onChange(seccion.id)}
            className={`inline-flex items-center gap-2 pb-2.5 pt-1 text-sm font-medium border-b-2 border-transparent -mb-px transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-moss-300 focus-visible:ring-offset-2 focus-visible:ring-offset-paper rounded-sm ${
              isActive ? 'text-ink' : 'text-ink-muted hover:text-ink hover:border-line-strong'
            }`}
          >
            <span>{seccion.label}</span>
            {hasBadge && (
              <span
                className={`inline-flex items-center justify-center rounded-full border px-1.5 py-0.5 text-[11px] leading-none font-medium tnum ${badgeToneClass}`}
              >
                {seccion.badge}
              </span>
            )}
          </button>
        )
      })}
    </div>
  )
}

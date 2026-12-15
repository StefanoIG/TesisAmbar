import { useEffect, useLayoutEffect, useRef } from 'react'
import { animate, DURATION, EASE, prefersReducedMotion, utils } from '../motion.js'

export default function SubNav({ secciones, activa, onChange }) {
  const containerRef = useRef(null)
  const indicatorRef = useRef(null)
  const btnRefs = useRef({})
  const hasMountedRef = useRef(false)

  useLayoutEffect(() => {
    const indicator = indicatorRef.current
    const activeBtn = btnRefs.current[activa]
    const container = containerRef.current
    if (!indicator || !activeBtn || !container) return undefined

    const left = activeBtn.offsetLeft
    const width = activeBtn.offsetWidth
    const top = activeBtn.offsetTop + activeBtn.offsetHeight - 2

    if (!hasMountedRef.current || prefersReducedMotion()) {
      hasMountedRef.current = true
      utils.set(indicator, {
        translateX: left,
        translateY: top,
        width,
        opacity: 1,
      })
      return undefined
    }

    const anim = animate(indicator, {
      translateX: left,
      translateY: top,
      width,
      opacity: 1,
      duration: DURATION.fast,
      ease: EASE.out,
    })

    return () => {
      try {
        anim.cancel()
      } catch {
        // ignore
      }
    }
  }, [activa, secciones])

  useEffect(() => {
    const syncPosition = () => {
      const indicator = indicatorRef.current
      const activeBtn = btnRefs.current[activa]
      if (!indicator || !activeBtn) return
      utils.set(indicator, {
        translateX: activeBtn.offsetLeft,
        translateY: activeBtn.offsetTop + activeBtn.offsetHeight - 2,
        width: activeBtn.offsetWidth,
      })
    }
    window.addEventListener('resize', syncPosition)
    let ro = null
    if (typeof ResizeObserver !== 'undefined' && containerRef.current) {
      ro = new ResizeObserver(syncPosition)
      ro.observe(containerRef.current)
    }
    return () => {
      window.removeEventListener('resize', syncPosition)
      ro?.disconnect()
    }
  }, [activa])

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
            className={`pb-2.5 pt-1 text-sm font-medium border-b-2 border-transparent -mb-px transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-moss-300 focus-visible:ring-offset-2 focus-visible:ring-offset-paper rounded-sm ${
              isActive ? 'text-ink' : 'text-ink-muted hover:text-ink hover:border-line-strong'
            }`}
          >
            {seccion.label}
          </button>
        )
      })}
    </div>
  )
}

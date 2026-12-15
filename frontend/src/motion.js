import { createElement, useEffect, useLayoutEffect, useRef, useState } from 'react'
import { animate, createScope, createTimeline, spring, stagger, svg, utils } from 'animejs'

export { animate, createScope, createTimeline, spring, stagger, svg, utils }

export const DURATION = {
  instant: 140,
  fast: 220,
  normal: 340,
  slow: 480,
  dramatic: 640,
  countUp: 620,
  chartDraw: 780,
}

export const EASE = {
  out: 'outQuart',
  expo: 'outExpo',
  cubic: 'outCubic',
  inOut: 'inOutQuart',
  sine: 'inOutSine',
  in: 'inQuad',
  linear: 'linear',
  back: 'outBack(1.4)',
  springSoft: () => spring({ bounce: 0.22, duration: 420 }),
  springSnappy: () => spring({ bounce: 0.34, duration: 360 }),
  springPop: () => spring({ bounce: 0.42, duration: 440 }),
}

export const EDITORIAL_CONFETTI_COLORS = [
  '#3D6B52', // moss
  '#C9A227', // ochre
  '#C2683F', // clay
  '#6E4E7A', // plum
  '#5F8C72', // moss-400
  '#D07F57', // clay-400
]

export function prefersReducedMotion() {
  if (typeof window === 'undefined' || typeof window.matchMedia !== 'function') return false
  return window.matchMedia('(prefers-reduced-motion: reduce)').matches
}

/**
 * React 18 StrictMode-safe wrapper around Anime.js v5 `createScope`.
 * Automatically skips when `prefers-reduced-motion: reduce` is active and reverts cleanly on unmount/re-run.
 */
export function useAnimeScope(ref, setupFn, deps = []) {
  useLayoutEffect(() => {
    const root = ref?.current
    if (!root || prefersReducedMotion()) return undefined
    const scope = createScope({ root })
    scope.add(setupFn)
    return () => {
      try {
        scope.revert()
      } catch {
        // Guard against detached nodes during rapid route/state switches.
      }
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps)
}

/**
 * Keeps a conditionally rendered overlay (drawer, modal, toast) mounted long enough
 * to play its Anime.js exit transition before unmounting.
 */
export function usePresence(isOpen, exitMs = DURATION.fast) {
  const [keepingMounted, setKeepingMounted] = useState(isOpen)

  useEffect(() => {
    if (isOpen) {
      setKeepingMounted(true)
      return undefined
    }
    if (!keepingMounted) return undefined
    if (prefersReducedMotion()) {
      setKeepingMounted(false)
      return undefined
    }
    const timer = setTimeout(() => setKeepingMounted(false), exitMs)
    return () => clearTimeout(timer)
  }, [isOpen, exitMs, keepingMounted])

  const mounted = isOpen || keepingMounted
  const exiting = !isOpen && keepingMounted
  return { mounted, exiting }
}

/**
 * Animates a single container/element entrance cleanly (no static opacity-0 traps).
 */
export function useEntrance(ref, options = {}, deps = []) {
  const {
    y = 10,
    x = 0,
    scale = null,
    duration = DURATION.normal,
    delay = 0,
    ease = EASE.out,
    enabled = true,
  } = options

  useLayoutEffect(() => {
    const el = ref?.current
    if (!enabled || !el || prefersReducedMotion()) return undefined

    const params = {
      opacity: [0, 1],
      duration,
      delay,
      ease: typeof ease === 'function' ? ease() : ease,
      onComplete: utils.cleanInlineStyles,
    }
    if (y !== 0) params.translateY = [y, 0]
    if (x !== 0) params.translateX = [x, 0]
    if (scale !== null) params.scale = [scale, 1]

    const anim = animate(el, params)
    return () => {
      try {
        anim.revert()
      } catch {
        // ignore
      }
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps)
}

/**
 * Staggers children matching `selector` inside `ref`.
 * Uses `useLayoutEffect` + `anim.revert()` for zero StrictMode leaks or stuck opacity.
 */
export function useStagger(ref, selector, options = {}, deps = []) {
  const {
    y = 10,
    x = 0,
    scale = null,
    step = 42,
    start = 0,
    duration = DURATION.normal,
    ease = EASE.out,
    enabled = true,
  } = options

  useLayoutEffect(() => {
    const root = ref?.current
    if (!enabled || !root || prefersReducedMotion()) return undefined

    const nodes = root.querySelectorAll(selector)
    if (!nodes.length) return undefined

    const params = {
      opacity: [0, 1],
      delay: stagger(step, { start }),
      duration,
      ease: typeof ease === 'function' ? ease() : ease,
      onComplete: utils.cleanInlineStyles,
    }
    if (y !== 0) params.translateY = [y, 0]
    if (x !== 0) params.translateX = [x, 0]
    if (scale !== null) params.scale = [scale, 1]

    const anim = animate(nodes, params)
    return () => {
      try {
        anim.revert()
      } catch {
        // ignore
      }
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps)
}

const NUMERIC_PATTERN = /^([+#-]?)(\d+(?:[.,]\d+)?)(\s*(?:%|pts?|días?|día|\/\d+)?)$/i

export function parseNumericDisplay(rawValue) {
  if (rawValue === null || rawValue === undefined) return null
  const text = String(rawValue).trim()
  if (!text) return null
  const match = text.match(NUMERIC_PATTERN)
  if (!match) return null

  const [, prefix, numPart, suffix] = match
  const usesComma = numPart.includes(',')
  const normalized = numPart.replace(',', '.')
  const target = Number(normalized)
  if (!Number.isFinite(target)) return null

  const decimalMatch = normalized.split('.')[1]
  const decimals = decimalMatch ? decimalMatch.length : 0

  return {
    original: text,
    prefix,
    target,
    decimals,
    usesComma,
    suffix,
  }
}

/**
 * Animates a numeric display inside `el` (supports integers, 1-decimal floats, `%`, `pts`, `días`, `/10`).
 * Leaves non-numeric strings (`--`, labels, dates) completely untouched.
 */
export function animateCountUp(el, rawValue, options = {}) {
  if (!el || prefersReducedMotion()) return null
  const parsed = parseNumericDisplay(rawValue)
  if (!parsed) return null

  const {
    from = 0,
    duration = DURATION.countUp,
    delay = 0,
    ease = EASE.expo,
  } = options

  if (parsed.target === from) {
    el.textContent = parsed.original
    return null
  }

  const counter = { val: from }
  const formatVal = (n) => {
    const fixed = parsed.decimals > 0 ? n.toFixed(parsed.decimals) : String(Math.round(n))
    const localized = parsed.usesComma ? fixed.replace('.', ',') : fixed
    return `${parsed.prefix}${localized}${parsed.suffix}`
  }

  el.textContent = formatVal(from)

  const anim = animate(counter, {
    val: parsed.target,
    duration,
    delay,
    ease,
    onUpdate: () => {
      el.textContent = formatVal(counter.val)
    },
    onComplete: () => {
      el.textContent = parsed.original
    },
  })

  return anim
}

/**
 * Tactile horizontal error/attention shake.
 */
export function shakeElement(el, options = {}) {
  if (!el || prefersReducedMotion()) return null
  const { distance = 6, duration = 360 } = options
  return animate(el, {
    translateX: [0, -distance, distance, -(distance * 0.65), distance * 0.65, -(distance * 0.3), 0],
    duration,
    ease: 'outQuad',
    onComplete: utils.cleanInlineStyles,
  })
}

/**
 * Subtle highlight/confirmation pulse.
 */
export function pulseElement(el, options = {}) {
  if (!el || prefersReducedMotion()) return null
  const { scale = 1.03, duration = 340 } = options
  return animate(el, {
    scale: [1, scale, 1],
    duration,
    ease: 'outQuad',
    onComplete: utils.cleanInlineStyles,
  })
}

/**
 * Crisp spring pop for badges, checkmarks, newly joined items, and score bumps.
 */
export function popElement(el, options = {}) {
  if (!el || prefersReducedMotion()) return null
  const { fromScale = 0.84, withOpacity = false, ease = EASE.springPop } = options
  const params = {
    scale: [fromScale, 1],
    ease: typeof ease === 'function' ? ease() : ease,
    onComplete: utils.cleanInlineStyles,
  }
  if (withOpacity) params.opacity = [0, 1]
  return animate(el, params)
}

/**
 * Lightweight editorial confetti burst anchored to `containerEl` (fixed portal overlay so
 * `overflow-hidden` ancestors never clip particles). Auto-cleans its DOM nodes on finish.
 */
export function celebrateBurst(containerEl, options = {}) {
  if (!containerEl || typeof document === 'undefined' || prefersReducedMotion()) return () => {}

  const {
    count = 28,
    spreadX = 160,
    spreadY = 120,
    duration = 1050,
    colors = EDITORIAL_CONFETTI_COLORS,
  } = options

  const rect = containerEl.getBoundingClientRect()
  const originX = rect.left + rect.width / 2
  const originY = rect.top + Math.min(rect.height * 0.38, 120)

  const overlay = document.createElement('div')
  overlay.setAttribute('aria-hidden', 'true')
  overlay.style.cssText =
    'position:fixed;inset:0;pointer-events:none;overflow:hidden;z-index:60;'

  const particles = []
  for (let i = 0; i < count; i += 1) {
    const piece = document.createElement('span')
    const isCircle = i % 3 === 0
    const w = isCircle ? 7 : 6 + (i % 4) * 2
    const h = isCircle ? 7 : 4 + ((i + 1) % 3) * 2
    const color = colors[i % colors.length]
    piece.style.cssText = `
      position:fixed;
      left:${originX}px;
      top:${originY}px;
      width:${w}px;
      height:${h}px;
      background:${color};
      border-radius:${isCircle ? '9999px' : '2px'};
      will-change:transform,opacity;
    `
    overlay.appendChild(piece)
    particles.push(piece)
  }

  document.body.appendChild(overlay)

  let cleaned = false
  const cleanup = () => {
    if (cleaned) return
    cleaned = true
    if (overlay.parentNode) overlay.parentNode.removeChild(overlay)
  }

  const anim = animate(particles, {
    translateX: () => (Math.random() - 0.5) * 2 * spreadX,
    translateY: () => -(40 + Math.random() * spreadY) + Math.random() * 140,
    rotate: () => (Math.random() - 0.5) * 520,
    scale: [0.3, 1.05, 0.7],
    opacity: [1, 1, 0],
    delay: stagger(14, { from: 'center' }),
    duration,
    ease: 'outQuart',
    onComplete: cleanup,
  })

  const fallbackTimer = setTimeout(cleanup, duration + 500)

  return () => {
    clearTimeout(fallbackTimer)
    try {
      anim.cancel()
    } catch {
      // ignore
    }
    cleanup()
  }
}

/**
 * Reusable Anime.js 3-dot bouncing typing indicator (pure JS, no JSX required).
 */
export function TypingDots({ className = '', dotClassName = 'bg-moss-500' }) {
  const rootRef = useRef(null)

  useLayoutEffect(() => {
    const root = rootRef.current
    if (!root || prefersReducedMotion()) return undefined
    const dots = root.querySelectorAll('[data-typing-dot]')
    if (!dots.length) return undefined

    const anim = animate(dots, {
      translateY: [0, -4, 0],
      opacity: [0.45, 1, 0.45],
      scale: [0.9, 1.15, 0.9],
      delay: stagger(120),
      duration: 640,
      loop: true,
      ease: 'inOutSine',
    })

    return () => {
      try {
        anim.revert()
      } catch {
        // ignore
      }
    }
  }, [])

  return createElement(
    'span',
    {
      ref: rootRef,
      'aria-hidden': 'true',
      className: `inline-flex items-center gap-1 align-middle ${className}`,
    },
    [0, 1, 2].map((i) =>
      createElement('span', {
        key: i,
        'data-typing-dot': '',
        className: `w-1.5 h-1.5 rounded-full ${dotClassName}`,
      })
    )
  )
}

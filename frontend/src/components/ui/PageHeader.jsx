import { useRef } from 'react'
import { DURATION, EASE, useEntrance } from '../../motion.js'

export default function PageHeader({ eyebrow, title, description, actions }) {
  const titleWrapRef = useRef(null)

  useEntrance(titleWrapRef, { y: 6, duration: DURATION.fast, ease: EASE.out }, [title])

  return (
    <header className="flex flex-wrap items-end justify-between gap-4">
      <div ref={titleWrapRef} className="min-w-0">
        {eyebrow && <p className="text-xs font-medium text-clay-600 uppercase tracking-wide mb-1.5">{eyebrow}</p>}
        <h1 className="font-display text-2xl md:text-3xl font-medium text-ink tracking-tight">{title}</h1>
        {description && <p className="text-sm text-ink-muted mt-2 max-w-prose">{description}</p>}
      </div>
      {actions && <div className="flex items-center gap-2">{actions}</div>}
    </header>
  )
}

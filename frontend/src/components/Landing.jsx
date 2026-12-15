import { useRef } from 'react'
import { DURATION, EASE, useStagger } from '../motion.js'
import AuthCard from './AuthCard.jsx'
import PinJoin from './PinJoin.jsx'

// Pantalla pública de entrada ("/" sin sesión): sin sidebar.
export default function Landing({ onSesion }) {
  const rootRef = useRef(null)

  useStagger(rootRef, '[data-landing-reveal]', { y: 14, step: 70, duration: DURATION.slow, ease: EASE.expo }, [])

  return (
    <div ref={rootRef} className="min-h-screen bg-paper text-ink flex flex-col">
      <header className="px-5 md:px-10 py-5 border-b border-line bg-surface">
        <p className="font-display text-lg font-medium tracking-tight leading-tight">Agente Educativo</p>
        <p className="text-xs text-ink-muted mt-0.5">Plataforma educativa · ULEAM</p>
      </header>

      <main className="flex-1 px-5 py-10 md:py-16">
        <div className="max-w-5xl mx-auto grid grid-cols-1 md:grid-cols-2 gap-10 md:gap-16 items-start">
          <div className="flex flex-col gap-8">
            <div data-landing-reveal="">
              <p className="text-xs font-medium text-clay-600 uppercase tracking-wide mb-2">Acceso</p>
              <h1 className="font-display text-3xl md:text-4xl font-medium tracking-tight">
                Refuerza tu aprendizaje con un tutor que conoce tu progreso
              </h1>
              <p className="text-sm text-ink-muted mt-4 max-w-prose">
                Chat educativo, seguimiento de tus resultados y juegos en vivo con cuestionarios creados por tu docente.
              </p>
            </div>

            <section data-landing-reveal="" className="flex flex-col gap-3">
              <h2 className="font-display text-xl font-medium">Unirse a un juego</h2>
              <p className="text-sm text-ink-muted">Ingresa el PIN que te compartió tu docente.</p>
              <PinJoin />
            </section>
          </div>

          <div data-landing-reveal="">
            <AuthCard onSesion={onSesion} />
          </div>
        </div>
      </main>
    </div>
  )
}

import { useRef } from 'react'
import { DURATION, EASE, useEntrance } from '../motion.js'
import { Card } from './ui'
import PinJoin from './PinJoin.jsx'

export default function UnirseTab() {
  const ref = useRef(null)
  useEntrance(ref, { y: 10, duration: DURATION.normal, ease: EASE.out }, [])

  return (
    <div ref={ref}>
      <Card
        title="Unirse a un juego"
        description="Ingresa el PIN que te compartió tu docente. Tu resultado se guardará en tu progreso."
      >
        <PinJoin />
      </Card>
    </div>
  )
}

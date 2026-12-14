import { Card } from './ui'
import PinJoin from './PinJoin.jsx'

export default function UnirseTab() {
  return (
    <Card
      title="Unirse a un juego"
      description="Ingresa el PIN que te compartió tu docente. Tu resultado se guardará en tu progreso."
    >
      <PinJoin />
    </Card>
  )
}

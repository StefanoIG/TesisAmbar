import { useState } from 'react'
import { ArrowRight } from 'lucide-react'
import { Button, Input } from './ui'

// Entrada de PIN: navega a /juego/<PIN>.
export default function PinJoin({ size = 'lg' }) {
  const [pin, setPin] = useState('')

  function unirse(event) {
    event.preventDefault()
    const limpio = pin.trim().toUpperCase()
    if (!limpio) return
    window.location.assign(`/juego/${encodeURIComponent(limpio)}`)
  }

  return (
    <form onSubmit={unirse} className="flex gap-2.5 w-full max-w-md">
      <Input
        type="text"
        aria-label="PIN de la partida"
        placeholder="PIN de la partida"
        autoCapitalize="characters"
        autoComplete="off"
        maxLength={12}
        value={pin}
        onChange={(event) => setPin(event.target.value.toUpperCase())}
        className={`font-display tracking-widest tnum ${size === 'lg' ? '!text-lg !py-2.5' : ''}`}
      />
      <Button type="submit" size={size} disabled={!pin.trim()} className="shrink-0">
        Unirse
        <ArrowRight size={15} />
      </Button>
    </form>
  )
}

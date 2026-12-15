import { useRef, useState } from 'react'
import { ArrowRight } from 'lucide-react'
import { shakeElement } from '../motion.js'
import { Button, Input } from './ui'

// Entrada de PIN: navega a /juego/<PIN>.
export default function PinJoin({ size = 'lg' }) {
  const [pin, setPin] = useState('')
  const formRef = useRef(null)

  function unirse(event) {
    event.preventDefault()
    const limpio = pin.trim().toUpperCase()
    if (!limpio) {
      shakeElement(formRef.current, { distance: 5 })
      return
    }
    window.location.assign(`/juego/${encodeURIComponent(limpio)}`)
  }

  return (
    <form ref={formRef} onSubmit={unirse} className="flex gap-2.5 w-full max-w-md">
      <Input
        type="text"
        aria-label="PIN de la partida"
        placeholder="Ej. 482910"
        autoCapitalize="characters"
        autoComplete="off"
        maxLength={12}
        value={pin}
        onChange={(event) => setPin(event.target.value.toUpperCase())}
        className={`font-display tracking-widest tnum ${size === 'lg' ? '!text-lg !py-2.5' : ''}`}
      />
      <Button type="submit" size={size} disabled={!pin.trim()} className="shrink-0 group">
        Unirse
        <ArrowRight size={15} className="transition-transform duration-150 group-hover:translate-x-0.5" />
      </Button>
    </form>
  )
}

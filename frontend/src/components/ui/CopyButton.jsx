import { useEffect, useRef, useState } from 'react'
import { Check, Copy } from 'lucide-react'
import { copiarTexto } from '../../api.js'
import Button from './Button.jsx'

// Botón "Copiar" con confirmación breve, aria-live y limpieza del timer al desmontar.
export default function CopyButton({ texto, label = 'Copiar', variant = 'secondary', size = 'sm', className = '' }) {
  const [copiado, setCopiado] = useState(false)
  const timerRef = useRef(null)

  useEffect(() => {
    return () => {
      if (timerRef.current) clearTimeout(timerRef.current)
    }
  }, [])

  async function copiar() {
    if (await copiarTexto(texto)) {
      setCopiado(true)
      if (timerRef.current) clearTimeout(timerRef.current)
      timerRef.current = setTimeout(() => setCopiado(false), 1800)
    }
  }

  return (
    <Button variant={variant} size={size} onClick={copiar} aria-label={label} className={className}>
      {copiado ? <Check size={14} aria-hidden="true" /> : <Copy size={14} aria-hidden="true" />}
      <span aria-live="polite">{copiado ? 'Copiado' : 'Copiar'}</span>
    </Button>
  )
}

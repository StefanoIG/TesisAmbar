import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { Check, Copy } from 'lucide-react'
import { copiarTexto } from '../../api.js'
import { popElement } from '../../motion.js'
import Button from './Button.jsx'

// Botón "Copiar" con confirmación breve, aria-live y limpieza del timer al desmontar.
export default function CopyButton({ texto, label = 'Copiar', variant = 'secondary', size = 'sm', className = '' }) {
  const [copiado, setCopiado] = useState(false)
  const timerRef = useRef(null)
  const iconRef = useRef(null)

  useEffect(() => {
    return () => {
      if (timerRef.current) clearTimeout(timerRef.current)
    }
  }, [])

  useLayoutEffect(() => {
    if (!copiado || !iconRef.current) return undefined
    const anim = popElement(iconRef.current, { fromScale: 0.6 })
    return () => {
      try {
        anim?.revert()
      } catch {
        // ignore
      }
    }
  }, [copiado])

  async function copiar() {
    if (await copiarTexto(texto)) {
      setCopiado(true)
      if (timerRef.current) clearTimeout(timerRef.current)
      timerRef.current = setTimeout(() => setCopiado(false), 1800)
    }
  }

  return (
    <Button variant={variant} size={size} onClick={copiar} aria-label={label} className={className}>
      <span ref={iconRef} className="inline-flex items-center">
        {copiado ? <Check size={14} aria-hidden="true" className="text-moss-600" /> : <Copy size={14} aria-hidden="true" />}
      </span>
      <span aria-live="polite">{copiado ? 'Copiado' : 'Copiar'}</span>
    </Button>
  )
}

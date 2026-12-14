import { useState } from 'react'
import { Check, Copy } from 'lucide-react'
import { copiarTexto } from '../../api.js'
import Button from './Button.jsx'

// Botón "Copiar" con confirmación breve. `label` describe qué se copia (accesibilidad).
export default function CopyButton({ texto, label = 'Copiar', variant = 'secondary', size = 'sm', className = '' }) {
  const [copiado, setCopiado] = useState(false)

  async function copiar() {
    if (await copiarTexto(texto)) {
      setCopiado(true)
      setTimeout(() => setCopiado(false), 1800)
    }
  }

  return (
    <Button variant={variant} size={size} onClick={copiar} aria-label={label} className={className}>
      {copiado ? <Check size={14} /> : <Copy size={14} />}
      {copiado ? 'Copiado' : 'Copiar'}
    </Button>
  )
}

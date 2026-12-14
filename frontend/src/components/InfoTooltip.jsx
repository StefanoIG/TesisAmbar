import { useEffect, useRef, useState } from 'react'
import { HelpCircle } from 'lucide-react'

export default function InfoTooltip({ texto }) {
  const [visible, setVisible] = useState(false)
  const containerRef = useRef(null)

  useEffect(() => {
    if (!visible) return
    function onClickOutside(event) {
      if (containerRef.current && !containerRef.current.contains(event.target)) {
        setVisible(false)
      }
    }
    document.addEventListener('click', onClickOutside)
    return () => document.removeEventListener('click', onClickOutside)
  }, [visible])

  return (
    <span
      ref={containerRef}
      className="relative inline-flex"
      onMouseEnter={() => setVisible(true)}
      onMouseLeave={() => setVisible(false)}
    >
      <button
        type="button"
        onClick={() => setVisible((prev) => !prev)}
        className="text-stone-400 hover:text-brand-600 transition-colors"
        aria-label="Ayuda"
      >
        <HelpCircle size={15} />
      </button>
      {visible && (
        <div
          role="tooltip"
          className="absolute z-20 left-1/2 -transtone-x-1/2 top-full mt-2 w-64 bg-stone-800 text-white text-xs leading-relaxed rounded-lg p-2.5 shadow-lg"
        >
          {texto}
        </div>
      )}
    </span>
  )
}

import { useCallback, useEffect, useState } from 'react'
import { pedirJson } from '../api.js'
import { Field, Select } from './ui'

const CLAVE = 'cursoSeleccionado'

export function etiquetaCurso(c) {
  return [c.nombre, c.paralelo && `Paralelo ${c.paralelo}`, c.periodo].filter(Boolean).join(' · ')
}

function leerGuardado() {
  try {
    return localStorage.getItem(CLAVE) || ''
  } catch {
    return ''
  }
}

// Cursos activos del docente/admin + curso seleccionado (se recuerda en localStorage).
// cursoId '' = "Todos los cursos". Si el curso guardado ya no existe o fue archivado, vuelve a ''.
export function useCursoFiltro(sesion, onSesionExpirada) {
  const [cursos, setCursos] = useState(null)
  const [cursoId, setCursoIdState] = useState(leerGuardado)

  useEffect(() => {
    let cancelado = false
    pedirJson('/docente/cursos?incluir_archivados=false', sesion, onSesionExpirada, 'No se pudieron cargar los cursos.')
      .then((data) => {
        if (cancelado) return
        setCursos(data)
        setCursoIdState((actual) => (actual && !data.some((c) => String(c.id) === actual) ? '' : actual))
      })
      .catch(() => {
        if (!cancelado) setCursos([])
      })
    return () => {
      cancelado = true
    }
  }, [sesion, onSesionExpirada])

  const setCursoId = useCallback((valor) => {
    const v = valor ? String(valor) : ''
    setCursoIdState(v)
    try {
      if (v) localStorage.setItem(CLAVE, v)
      else localStorage.removeItem(CLAVE)
    } catch {
      // localStorage no disponible: la selección solo dura mientras la pestaña esté abierta.
    }
  }, [])

  return { cursos, cursoId, setCursoId }
}

// Selector "Todos los cursos" + cursos. Si no hay cursos no se muestra nada (nada que filtrar).
export default function CursoSelect({ cursos, value, onChange, label = 'Curso', todos = 'Todos los cursos', help, className = '' }) {
  if (!cursos || cursos.length === 0) return null
  return (
    <Field label={label} help={help} className={className}>
      <Select value={value} onChange={(event) => onChange(event.target.value)}>
        <option value="">{todos}</option>
        {cursos.map((c) => (
          <option key={c.id} value={c.id}>
            {etiquetaCurso(c)}
          </option>
        ))}
      </Select>
    </Field>
  )
}

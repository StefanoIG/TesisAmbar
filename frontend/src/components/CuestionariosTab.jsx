import { useCallback, useEffect, useRef, useState } from 'react'
import { ArrowDown, ArrowLeft, ArrowUp, Copy, Pencil, Plus, Trash2, X } from 'lucide-react'
import { API_BASE, fetchConSesion, formatearFecha, mensajeDeError } from '../api.js'
import Spinner from './Spinner.jsx'
import { Badge, Button, Card, EmptyState, Field, Input, Notice, Table, THead, Th, TBody, Tr, Td, Textarea } from './ui'

// Límites del backend (cuestionarios.py).
const MAX_PREGUNTAS = 50
const MIN_OPCIONES = 2
const MAX_OPCIONES = 4
const MAX_TITULO = 150

let contadorClaves = 0
const nuevaClave = () => `p${(contadorClaves += 1)}`

function preguntaVacia() {
  return { clave: nuevaClave(), enunciado: '', opciones: ['', ''], correcta_index: 0, tema: '' }
}

function formularioVacio() {
  return { id: null, titulo: '', descripcion: '', materia: '', preguntas: [preguntaVacia()] }
}

function desdeApi(c) {
  return {
    id: c.id,
    titulo: c.titulo || '',
    descripcion: c.descripcion || '',
    materia: c.materia || '',
    preguntas: (c.preguntas || []).map((p) => ({
      clave: nuevaClave(),
      enunciado: p.enunciado,
      opciones: [...p.opciones],
      correcta_index: p.correcta_index,
      tema: p.tema || '',
    })),
  }
}

// Payload del backend; también sirve como huella para detectar cambios sin guardar.
function haciaApi(f) {
  return {
    titulo: f.titulo.trim(),
    descripcion: f.descripcion.trim() || null,
    materia: f.materia.trim() || null,
    preguntas: f.preguntas.map((p) => ({
      enunciado: p.enunciado.trim(),
      opciones: p.opciones.map((o) => o.trim()),
      correcta_index: p.correcta_index,
      tema: p.tema.trim() || null,
    })),
  }
}

// Espejo de cuestionarios.validar_cuestionario. Devuelve una lista de mensajes.
function validar(f) {
  const errores = []
  const titulo = f.titulo.trim()
  if (!titulo) errores.push('El título es obligatorio.')
  else if (titulo.length > MAX_TITULO) errores.push(`El título es demasiado largo (máximo ${MAX_TITULO} caracteres).`)
  if (f.preguntas.length === 0) errores.push('El cuestionario debe tener al menos una pregunta.')
  if (f.preguntas.length > MAX_PREGUNTAS) errores.push(`El cuestionario puede tener como máximo ${MAX_PREGUNTAS} preguntas.`)
  f.preguntas.forEach((p, i) => {
    const n = i + 1
    if (!p.enunciado.trim()) errores.push(`Pregunta ${n}: el enunciado es obligatorio.`)
    if (p.opciones.length < MIN_OPCIONES || p.opciones.length > MAX_OPCIONES) {
      errores.push(`Pregunta ${n}: debe tener entre ${MIN_OPCIONES} y ${MAX_OPCIONES} opciones.`)
    }
    if (p.opciones.some((o) => !o.trim())) errores.push(`Pregunta ${n}: las opciones no pueden estar vacías.`)
    if (p.correcta_index < 0 || p.correcta_index >= p.opciones.length) {
      errores.push(`Pregunta ${n}: marca cuál es la respuesta correcta.`)
    }
  })
  return errores
}

export default function CuestionariosTab({ sesion, onSesionExpirada, onDirtyChange }) {
  const [editor, setEditor] = useState(null) // { form, base } mientras se edita
  const [lista, setLista] = useState(null)
  const [error, setError] = useState('')
  const [aviso, setAviso] = useState(null) // { texto, ok }

  const cargarLista = useCallback(async () => {
    try {
      const response = await fetchConSesion(`${API_BASE}/docente/cuestionarios`, {}, sesion.token, onSesionExpirada)
      if (!response.ok) throw new Error(await mensajeDeError(response, 'No se pudieron cargar los cuestionarios.'))
      setLista(await response.json())
      setError('')
    } catch (err) {
      setError(err.message)
    }
  }, [sesion.token, onSesionExpirada])

  useEffect(() => {
    cargarLista()
  }, [cargarLista])

  // Al desmontar la pestaña ya no hay cambios pendientes que proteger.
  useEffect(() => () => onDirtyChange(false), [onDirtyChange])

  async function abrirEditor(id) {
    setAviso(null)
    if (id === null) {
      const form = formularioVacio()
      setEditor({ form, base: JSON.stringify(haciaApi(form)) })
      return
    }
    try {
      const response = await fetchConSesion(`${API_BASE}/docente/cuestionarios/${id}`, {}, sesion.token, onSesionExpirada)
      if (!response.ok) throw new Error(await mensajeDeError(response))
      const form = desdeApi(await response.json())
      setEditor({ form, base: JSON.stringify(haciaApi(form)) })
    } catch (err) {
      setAviso({ texto: err.message, ok: false })
    }
  }

  function cerrarEditor() {
    onDirtyChange(false)
    setEditor(null)
    cargarLista()
  }

  if (editor) {
    return (
      <Editor
        inicial={editor}
        sesion={sesion}
        onSesionExpirada={onSesionExpirada}
        onDirtyChange={onDirtyChange}
        onCerrar={cerrarEditor}
      />
    )
  }

  return (
    <ListaCuestionarios
      lista={lista}
      error={error}
      aviso={aviso}
      setAviso={setAviso}
      sesion={sesion}
      onSesionExpirada={onSesionExpirada}
      onEditar={abrirEditor}
      onRecargar={cargarLista}
    />
  )
}

function ListaCuestionarios({ lista, error, aviso, setAviso, sesion, onSesionExpirada, onEditar, onRecargar }) {
  const [confirmarId, setConfirmarId] = useState(null)
  const [ocupadoId, setOcupadoId] = useState(null)

  async function accion(id, metodo, sufijo, textoOk) {
    setOcupadoId(id)
    setAviso(null)
    try {
      const response = await fetchConSesion(
        `${API_BASE}/docente/cuestionarios/${id}${sufijo}`,
        { method: metodo },
        sesion.token,
        onSesionExpirada
      )
      if (!response.ok) throw new Error(await mensajeDeError(response))
      setAviso({ texto: textoOk, ok: true })
      setConfirmarId(null)
      await onRecargar()
    } catch (err) {
      setAviso({ texto: err.message, ok: false })
    } finally {
      setOcupadoId(null)
    }
  }

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-sm text-ink-muted max-w-prose">
          Crea cuestionarios con preguntas de opción múltiple y úsalos en tus juegos en vivo. Los ejemplos son de solo
          lectura: duplícalos para editarlos.
        </p>
        <Button onClick={() => onEditar(null)}>
          <Plus size={15} />
          Nuevo cuestionario
        </Button>
      </div>

      {aviso && <Notice tone={aviso.ok ? 'success' : 'danger'}>{aviso.texto}</Notice>}
      {error && <Notice tone="danger">{error}</Notice>}
      {!lista && !error && <Spinner label="Cargando cuestionarios..." />}
      {lista && lista.length === 0 && (
        <EmptyState title="Todavía no tienes cuestionarios">Crea el primero con el botón "Nuevo cuestionario".</EmptyState>
      )}

      {lista && lista.length > 0 && (
        <Table>
          <THead>
            <Th>Título</Th>
            <Th>Materia</Th>
            <Th align="right">Preguntas</Th>
            <Th>Actualizado</Th>
            <Th />
          </THead>
          <TBody>
            {lista.map((c) => {
              const ocupado = ocupadoId === c.id
              return (
                <Tr key={c.id}>
                  <Td>
                    <span className="flex flex-wrap items-center gap-2">
                      <span className="font-medium">{c.titulo}</span>
                      {c.es_ejemplo && <Badge tone="clay">Ejemplo</Badge>}
                    </span>
                    {c.descripcion && <span className="block text-xs text-ink-muted mt-0.5 line-clamp-1">{c.descripcion}</span>}
                  </Td>
                  <Td>{c.materia || '--'}</Td>
                  <Td align="right" numeric>
                    {c.total_preguntas}
                  </Td>
                  <Td numeric>{formatearFecha(c.actualizado_en)}</Td>
                  <Td align="right">
                    {confirmarId === c.id ? (
                      <span className="inline-flex flex-wrap items-center justify-end gap-2">
                        <span className="text-xs text-ink-muted">¿Eliminar este cuestionario?</span>
                        <Button
                          variant="danger"
                          size="sm"
                          disabled={ocupado}
                          onClick={() => accion(c.id, 'DELETE', '', 'Cuestionario eliminado.')}
                        >
                          Sí, eliminar
                        </Button>
                        <Button variant="secondary" size="sm" onClick={() => setConfirmarId(null)}>
                          <X size={13} />
                          Cancelar
                        </Button>
                      </span>
                    ) : (
                      <span className="inline-flex flex-wrap items-center justify-end gap-2">
                        {!c.es_ejemplo && (
                          <Button variant="secondary" size="sm" onClick={() => onEditar(c.id)} disabled={ocupado}>
                            <Pencil size={13} />
                            Editar
                          </Button>
                        )}
                        <Button
                          variant="secondary"
                          size="sm"
                          disabled={ocupado}
                          onClick={() => accion(c.id, 'POST', '/duplicar', 'Cuestionario duplicado. Ya puedes editar la copia.')}
                        >
                          <Copy size={13} />
                          Duplicar
                        </Button>
                        {!c.es_ejemplo && (
                          <Button variant="ghost" size="sm" disabled={ocupado} onClick={() => setConfirmarId(c.id)}>
                            <Trash2 size={13} />
                            Eliminar
                          </Button>
                        )}
                      </span>
                    )}
                  </Td>
                </Tr>
              )
            })}
          </TBody>
        </Table>
      )}
    </div>
  )
}

function Editor({ inicial, sesion, onSesionExpirada, onDirtyChange, onCerrar }) {
  const [form, setForm] = useState(inicial.form)
  const [base, setBase] = useState(inicial.base)
  const [guardando, setGuardando] = useState(false)
  const [errores, setErrores] = useState([])
  const [aviso, setAviso] = useState(null)
  const [confirmarSalida, setConfirmarSalida] = useState(false)
  const arribaRef = useRef(null)

  const sucio = JSON.stringify(haciaApi(form)) !== base

  useEffect(() => {
    onDirtyChange(sucio)
  }, [sucio, onDirtyChange])

  function campo(nombre) {
    return (event) => setForm((f) => ({ ...f, [nombre]: event.target.value }))
  }

  function cambiarPregunta(indice, cambios) {
    setForm((f) => ({ ...f, preguntas: f.preguntas.map((p, i) => (i === indice ? { ...p, ...cambios } : p)) }))
  }

  function cambiarOpcion(indice, j, valor) {
    setForm((f) => ({
      ...f,
      preguntas: f.preguntas.map((p, i) =>
        i === indice ? { ...p, opciones: p.opciones.map((o, k) => (k === j ? valor : o)) } : p
      ),
    }))
  }

  function agregarOpcion(indice) {
    setForm((f) => ({
      ...f,
      preguntas: f.preguntas.map((p, i) =>
        i === indice && p.opciones.length < MAX_OPCIONES ? { ...p, opciones: [...p.opciones, ''] } : p
      ),
    }))
  }

  function quitarOpcion(indice, j) {
    setForm((f) => ({
      ...f,
      preguntas: f.preguntas.map((p, i) => {
        if (i !== indice || p.opciones.length <= MIN_OPCIONES) return p
        const opciones = p.opciones.filter((_, k) => k !== j)
        let correcta = p.correcta_index
        if (j === correcta) correcta = 0
        else if (j < correcta) correcta -= 1
        return { ...p, opciones, correcta_index: correcta }
      }),
    }))
  }

  function agregarPregunta() {
    setForm((f) => (f.preguntas.length >= MAX_PREGUNTAS ? f : { ...f, preguntas: [...f.preguntas, preguntaVacia()] }))
  }

  function quitarPregunta(indice) {
    setForm((f) => ({ ...f, preguntas: f.preguntas.filter((_, i) => i !== indice) }))
  }

  function mover(indice, delta) {
    setForm((f) => {
      const destino = indice + delta
      if (destino < 0 || destino >= f.preguntas.length) return f
      const preguntas = [...f.preguntas]
      ;[preguntas[indice], preguntas[destino]] = [preguntas[destino], preguntas[indice]]
      return { ...f, preguntas }
    })
  }

  async function guardar(event) {
    event.preventDefault()
    setAviso(null)
    const problemas = validar(form)
    setErrores(problemas)
    if (problemas.length > 0) {
      arribaRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' })
      return
    }
    setGuardando(true)
    try {
      const response = await fetchConSesion(
        `${API_BASE}/docente/cuestionarios${form.id ? `/${form.id}` : ''}`,
        {
          method: form.id ? 'PUT' : 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(haciaApi(form)),
        },
        sesion.token,
        onSesionExpirada
      )
      if (!response.ok) throw new Error(await mensajeDeError(response, 'No se pudo guardar el cuestionario.'))
      const guardado = desdeApi(await response.json())
      setForm(guardado)
      setBase(JSON.stringify(haciaApi(guardado)))
      setAviso({ texto: 'Cuestionario guardado.', ok: true })
    } catch (err) {
      setAviso({ texto: err.message, ok: false })
      arribaRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' })
    } finally {
      setGuardando(false)
    }
  }

  function volver() {
    if (sucio) setConfirmarSalida(true)
    else onCerrar()
  }

  return (
    <form onSubmit={guardar} noValidate className="flex flex-col gap-6">
      <div ref={arribaRef} className="flex flex-wrap items-center justify-between gap-3 scroll-mt-6">
        <Button variant="ghost" onClick={volver}>
          <ArrowLeft size={15} />
          Volver a la lista
        </Button>
        <div className="flex items-center gap-3">
          {sucio && <span className="text-xs text-ochre-700">Cambios sin guardar</span>}
          <Button type="submit" disabled={guardando}>
            {guardando ? 'Guardando...' : form.id ? 'Guardar cambios' : 'Crear cuestionario'}
          </Button>
        </div>
      </div>

      {confirmarSalida && (
        <Notice tone="warning">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <span>Tienes cambios sin guardar. Si vuelves ahora, se perderán.</span>
            <span className="flex gap-2">
              <Button size="sm" variant="secondary" onClick={() => setConfirmarSalida(false)}>
                Seguir editando
              </Button>
              <Button size="sm" variant="danger" onClick={onCerrar}>
                Salir sin guardar
              </Button>
            </span>
          </div>
        </Notice>
      )}

      {aviso && <Notice tone={aviso.ok ? 'success' : 'danger'}>{aviso.texto}</Notice>}
      {errores.length > 0 && (
        <Notice tone="danger">
          <p className="font-medium">Revisa estos puntos antes de guardar:</p>
          <ul className="list-disc list-inside mt-1">
            {errores.map((mensaje, i) => (
              <li key={i}>{mensaje}</li>
            ))}
          </ul>
        </Notice>
      )}

      <Card title={form.id ? 'Datos del cuestionario' : 'Nuevo cuestionario'}>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <Field label="Título" className="sm:col-span-2">
            <Input type="text" maxLength={MAX_TITULO} value={form.titulo} onChange={campo('titulo')} />
          </Field>
          <Field label="Materia (opcional)">
            <Input type="text" value={form.materia} onChange={campo('materia')} placeholder="Ej: Matemáticas" />
          </Field>
          <Field label="Descripción (opcional)" className="sm:col-span-2">
            <Textarea value={form.descripcion} onChange={campo('descripcion')} className="min-h-16" />
          </Field>
        </div>
      </Card>

      <section className="flex flex-col gap-4">
        <h2 className="text-base font-semibold text-ink tnum">
          Preguntas ({form.preguntas.length} de {MAX_PREGUNTAS})
        </h2>

        {form.preguntas.map((p, i) => (
          <Card key={p.clave} bodyClassName="p-5">
            <div className="flex items-center justify-between gap-3">
              <span className="font-display text-lg text-ink tnum">Pregunta {i + 1}</span>
              <span className="flex items-center gap-1">
                <Button variant="ghost" size="sm" onClick={() => mover(i, -1)} disabled={i === 0} aria-label="Subir pregunta">
                  <ArrowUp size={14} />
                </Button>
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={() => mover(i, 1)}
                  disabled={i === form.preguntas.length - 1}
                  aria-label="Bajar pregunta"
                >
                  <ArrowDown size={14} />
                </Button>
                <Button variant="ghost" size="sm" onClick={() => quitarPregunta(i)} aria-label="Eliminar pregunta">
                  <Trash2 size={14} />
                  Eliminar
                </Button>
              </span>
            </div>

            <Field label="Enunciado">
              <Textarea
                value={p.enunciado}
                onChange={(event) => cambiarPregunta(i, { enunciado: event.target.value })}
                className="min-h-16"
              />
            </Field>

            <fieldset className="flex flex-col gap-2">
              <legend className="text-sm font-medium text-ink mb-1">Opciones (marca la correcta)</legend>
              {p.opciones.map((opcion, j) => (
                <div key={j} className="flex items-center gap-2.5">
                  <input
                    type="radio"
                    name={`correcta-${p.clave}`}
                    checked={p.correcta_index === j}
                    onChange={() => cambiarPregunta(i, { correcta_index: j })}
                    aria-label={`Marcar la opción ${j + 1} como correcta`}
                    className="accent-moss-500 shrink-0"
                  />
                  <Input
                    type="text"
                    aria-label={`Opción ${j + 1} de la pregunta ${i + 1}`}
                    value={opcion}
                    onChange={(event) => cambiarOpcion(i, j, event.target.value)}
                    placeholder={`Opción ${j + 1}`}
                  />
                  <Button
                    variant="ghost"
                    size="sm"
                    onClick={() => quitarOpcion(i, j)}
                    disabled={p.opciones.length <= MIN_OPCIONES}
                    aria-label={`Quitar la opción ${j + 1}`}
                  >
                    <X size={14} />
                  </Button>
                </div>
              ))}
              <div>
                <Button variant="secondary" size="sm" onClick={() => agregarOpcion(i)} disabled={p.opciones.length >= MAX_OPCIONES}>
                  <Plus size={13} />
                  Agregar opción
                </Button>
              </div>
            </fieldset>

            <Field label="Tema (opcional)" help="Se usa para recomendar qué repasar a cada estudiante.">
              <Input type="text" value={p.tema} onChange={(event) => cambiarPregunta(i, { tema: event.target.value })} />
            </Field>
          </Card>
        ))}

        <div>
          <Button variant="secondary" onClick={agregarPregunta} disabled={form.preguntas.length >= MAX_PREGUNTAS}>
            <Plus size={15} />
            Agregar pregunta
          </Button>
        </div>
      </section>
    </form>
  )
}

import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { ArrowDown, ArrowUp, CheckCircle2, Clock, Copy, Eye, Pencil, Plus, Tag, Trash2, X } from 'lucide-react'
import { API_BASE, fetchConSesion, formatearFecha, mensajeDeError } from '../api.js'
import { MATERIAS_COMUNES, plural } from '../formatters.js'
import { LETRAS_OPCION } from '../hooks.js'
import { animate, DURATION, EASE, prefersReducedMotion, pulseElement, useEntrance, utils } from '../motion.js'
import ConfirmarConPasswordModal from './ConfirmarConPasswordModal.jsx'
import Spinner from './Spinner.jsx'
import {
  Badge,
  Button,
  Card,
  EmptyState,
  Field,
  Input,
  Notice,
  SearchInput,
  Select,
  SubViewHeader,
  Table,
  THead,
  Th,
  TBody,
  Tr,
  Td,
  Textarea,
} from './ui'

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
    es_ejemplo: !!c.es_ejemplo,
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
  const [vistaPrevia, setVistaPrevia] = useState(null) // cuestionario completo en modo solo lectura
  const [abriendoId, setAbriendoId] = useState(null)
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
    setVistaPrevia(null)
    if (id === null) {
      const form = formularioVacio()
      setEditor({ form, base: JSON.stringify(haciaApi(form)) })
      return
    }
    setAbriendoId(id)
    try {
      const response = await fetchConSesion(`${API_BASE}/docente/cuestionarios/${id}`, {}, sesion.token, onSesionExpirada)
      if (!response.ok) throw new Error(await mensajeDeError(response))
      const form = desdeApi(await response.json())
      setEditor({ form, base: JSON.stringify(haciaApi(form)) })
    } catch (err) {
      setAviso({ texto: err.message, ok: false })
    } finally {
      setAbriendoId(null)
    }
  }

  async function abrirVistaPrevia(id) {
    setAviso(null)
    const response = await fetchConSesion(`${API_BASE}/docente/cuestionarios/${id}`, {}, sesion.token, onSesionExpirada)
    if (!response.ok) throw new Error(await mensajeDeError(response))
    setVistaPrevia(await response.json())
  }

  async function duplicarDesdePrevia(id) {
    setAbriendoId(id)
    setAviso(null)
    try {
      const response = await fetchConSesion(
        `${API_BASE}/docente/cuestionarios/${id}/duplicar`,
        { method: 'POST' },
        sesion.token,
        onSesionExpirada
      )
      if (!response.ok) throw new Error(await mensajeDeError(response))
      const copia = await response.json()
      await cargarLista()
      setVistaPrevia(null)
      if (copia?.id) {
        const form = desdeApi(copia)
        setEditor({ form, base: JSON.stringify(haciaApi(form)) })
      } else {
        setAviso({ texto: 'Cuestionario duplicado. Ya puedes editar la copia.', ok: true })
      }
    } catch (err) {
      setAviso({ texto: err.message, ok: false })
    } finally {
      setAbriendoId(null)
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

  if (vistaPrevia) {
    return (
      <VistaPrevia
        cuestionario={vistaPrevia}
        ocupado={abriendoId === vistaPrevia.id}
        onVolver={() => setVistaPrevia(null)}
        onEditar={() => abrirEditor(vistaPrevia.id)}
        onDuplicar={() => duplicarDesdePrevia(vistaPrevia.id)}
      />
    )
  }

  return (
    <ListaCuestionarios
      lista={lista}
      error={error}
      aviso={aviso}
      setAviso={setAviso}
      abriendoId={abriendoId}
      sesion={sesion}
      onSesionExpirada={onSesionExpirada}
      onEditar={abrirEditor}
      onVerPrevia={abrirVistaPrevia}
      onRecargar={cargarLista}
    />
  )
}

function VistaPrevia({ cuestionario, ocupado, onVolver, onEditar, onDuplicar }) {
  const rootRef = useRef(null)
  useEntrance(rootRef, { y: 10, duration: DURATION.normal, ease: EASE.out }, [cuestionario.id])

  const preguntas = cuestionario.preguntas || []
  const metaTexto = [
    plural(preguntas.length, 'pregunta', 'preguntas'),
    cuestionario.actualizado_en ? `Actualizado ${formatearFecha(cuestionario.actualizado_en)}` : null,
  ]
    .filter(Boolean)
    .join(' · ')

  return (
    <div ref={rootRef} className="flex flex-col gap-6 max-w-3xl">
      <SubViewHeader
        backLabel="Volver a cuestionarios"
        onBack={onVolver}
        title={cuestionario.titulo}
        badges={
          <>
            {cuestionario.es_ejemplo && <Badge tone="clay">Ejemplo · solo lectura</Badge>}
            {cuestionario.materia && <Badge tone="moss">{cuestionario.materia}</Badge>}
          </>
        }
        subtitle={cuestionario.descripcion ? `${cuestionario.descripcion} · ${metaTexto}` : metaTexto}
        actions={
          <>
            {!cuestionario.es_ejemplo && (
              <Button variant="secondary" onClick={onEditar} disabled={ocupado} className="whitespace-nowrap">
                <Pencil size={14} />
                Editar
              </Button>
            )}
            <Button onClick={onDuplicar} disabled={ocupado} className="whitespace-nowrap">
              <Copy size={14} />
              {ocupado ? 'Duplicando...' : cuestionario.es_ejemplo ? 'Duplicar para editar' : 'Duplicar'}
            </Button>
          </>
        }
      />

      <section className="flex flex-col gap-4">
        {preguntas.map((p, i) => (
          <Card key={i} bodyClassName="p-5 gap-4">
            <div className="flex flex-wrap items-start justify-between gap-2">
              <p className="font-medium text-ink">
                <span className="font-display text-ink-muted mr-2 tnum">{i + 1}.</span>
                {p.enunciado}
              </p>
              {p.tema && <Badge>{p.tema}</Badge>}
            </div>
            <ul className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
              {(p.opciones || []).map((opcion, j) => {
                const esCorrecta = j === p.correcta_index
                return (
                  <li
                    key={j}
                    className={`rounded-lg border px-3.5 py-2.5 text-sm flex items-center gap-2.5 ${
                      esCorrecta
                        ? 'border-moss-400 bg-moss-50/80 text-moss-800 font-medium'
                        : 'border-line bg-paper/60 text-ink-muted'
                    }`}
                  >
                    <span
                      className={`w-6 h-6 rounded-md text-xs font-semibold flex items-center justify-center shrink-0 ${
                        esCorrecta ? 'bg-moss-500 text-white' : 'bg-surface border border-line text-ink-muted'
                      }`}
                    >
                      {LETRAS_OPCION[j] || j + 1}
                    </span>
                    <span className="flex-1">{opcion}</span>
                    {esCorrecta && <CheckCircle2 size={15} className="text-moss-600 shrink-0" />}
                  </li>
                )
              })}
            </ul>
          </Card>
        ))}
      </section>
    </div>
  )
}

function ListaCuestionarios({
  lista,
  error,
  aviso,
  setAviso,
  abriendoId,
  sesion,
  onSesionExpirada,
  onEditar,
  onVerPrevia,
  onRecargar,
}) {
  const [modalAccion, setModalAccion] = useState(null) // { tipo: 'ver' | 'eliminar', cuestionario }
  const [duplicandoId, setDuplicandoId] = useState(null)
  const [eliminandoId, setEliminandoId] = useState(null)
  const [busqueda, setBusqueda] = useState('')
  const [materiaFiltro, setMateriaFiltro] = useState('')
  const listRootRef = useRef(null)

  useEntrance(listRootRef, { y: 8, duration: DURATION.fast, ease: EASE.out }, [])

  const materiasDisponibles = useMemo(() => {
    if (!lista) return []
    return [...new Set(lista.map((c) => (c.materia || '').trim()).filter(Boolean))].sort((a, b) =>
      a.localeCompare(b, 'es')
    )
  }, [lista])

  const filtrados = useMemo(() => {
    if (!lista) return []
    const q = busqueda.trim().toLowerCase()
    return lista.filter((c) => {
      if (materiaFiltro && (c.materia || '').trim() !== materiaFiltro) return false
      if (!q) return true
      return (
        (c.titulo || '').toLowerCase().includes(q) ||
        (c.descripcion || '').toLowerCase().includes(q) ||
        (c.materia || '').toLowerCase().includes(q)
      )
    })
  }, [lista, busqueda, materiaFiltro])

  async function duplicar(id) {
    setDuplicandoId(id)
    setAviso(null)
    try {
      const response = await fetchConSesion(
        `${API_BASE}/docente/cuestionarios/${id}/duplicar`,
        { method: 'POST' },
        sesion.token,
        onSesionExpirada
      )
      if (!response.ok) throw new Error(await mensajeDeError(response))
      setAviso({ texto: 'Cuestionario duplicado. Ya puedes editar la copia.', ok: true })
      await onRecargar()
    } catch (err) {
      setAviso({ texto: err.message, ok: false })
    } finally {
      setDuplicandoId(null)
    }
  }

  async function eliminar(id) {
    setEliminandoId(id)
    setAviso(null)
    try {
      const response = await fetchConSesion(
        `${API_BASE}/docente/cuestionarios/${id}`,
        { method: 'DELETE' },
        sesion.token,
        onSesionExpirada
      )
      if (!response.ok) throw new Error(await mensajeDeError(response))
      setAviso({ texto: 'Cuestionario eliminado.', ok: true })
      await onRecargar()
    } finally {
      setEliminandoId(null)
    }
  }

  const esVer = modalAccion?.tipo === 'ver'
  const tituloCuestionarioModal = modalAccion?.cuestionario?.titulo || ''

  return (
    <div ref={listRootRef} className="flex flex-col gap-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-sm text-ink-muted max-w-prose">
          Crea cuestionarios con preguntas de opción múltiple y úsalos en tus juegos en vivo. Los ejemplos son de solo
          lectura: puedes ver sus preguntas o duplicarlos para editarlos.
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
        <>
          <div className="flex flex-wrap items-center gap-3">
            <SearchInput
              value={busqueda}
              onChange={setBusqueda}
              ariaLabel="Buscar cuestionario"
              placeholder="Buscar por título o materia..."
              className="flex-1 min-w-[220px] max-w-sm"
            />
            {materiasDisponibles.length > 0 && (
              <Select
                fullWidth={false}
                aria-label="Filtrar por materia"
                value={materiaFiltro}
                onChange={(event) => setMateriaFiltro(event.target.value)}
                className="min-w-[13rem]"
              >
                <option value="">Todas las materias</option>
                {materiasDisponibles.map((m) => (
                  <option key={m} value={m}>
                    {m}
                  </option>
                ))}
              </Select>
            )}
          </div>

          {filtrados.length === 0 ? (
            <EmptyState>No se encontraron cuestionarios con esos filtros.</EmptyState>
          ) : (
            <Table>
              <THead>
                <Th>Título</Th>
                <Th>Materia</Th>
                <Th align="right">Preguntas</Th>
                <Th>Actualizado</Th>
                <Th />
              </THead>
              <TBody>
                {filtrados.map((c) => {
                  const ocupado = duplicandoId === c.id || eliminandoId === c.id || abriendoId === c.id
                  const cargandoAbrir = abriendoId === c.id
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
                        <span className="inline-flex flex-wrap items-center justify-end gap-1.5">
                          <Button
                            variant="secondary"
                            size="sm"
                            className="whitespace-nowrap"
                            onClick={() => setModalAccion({ tipo: 'ver', cuestionario: c })}
                            disabled={ocupado}
                          >
                            <Eye size={13} />
                            Ver preguntas
                          </Button>
                          {!c.es_ejemplo && (
                            <Button
                              variant="secondary"
                              size="sm"
                              className="whitespace-nowrap"
                              onClick={() => onEditar(c.id)}
                              disabled={ocupado}
                            >
                              <Pencil size={13} />
                              {cargandoAbrir ? 'Abriendo...' : 'Editar'}
                            </Button>
                          )}
                          <Button
                            variant="secondary"
                            size="sm"
                            className="whitespace-nowrap"
                            disabled={ocupado}
                            onClick={() => duplicar(c.id)}
                          >
                            <Copy size={13} />
                            {duplicandoId === c.id ? 'Duplicando...' : 'Duplicar'}
                          </Button>
                          {!c.es_ejemplo && (
                            <Button
                              variant="secondary"
                              size="sm"
                              className="text-danger border-danger/30 hover:bg-danger-50 hover:border-danger/50 hover:text-danger whitespace-nowrap"
                              disabled={ocupado}
                              onClick={() => setModalAccion({ tipo: 'eliminar', cuestionario: c })}
                            >
                              <Trash2 size={13} />
                              {eliminandoId === c.id ? 'Eliminando...' : 'Eliminar'}
                            </Button>
                          )}
                        </span>
                      </Td>
                    </Tr>
                  )
                })}
              </TBody>
            </Table>
          )}
        </>
      )}

      <ConfirmarConPasswordModal
        abierto={Boolean(modalAccion)}
        titulo={esVer ? '¿Ver las preguntas del cuestionario?' : '¿Eliminar este cuestionario?'}
        descripcion={
          esVer
            ? `Vas a abrir el contenido completo y las respuestas correctas de «${tituloCuestionarioModal}».`
            : `Se eliminará «${tituloCuestionarioModal}» de forma permanente. Las partidas ya finalizadas conservarán su historial.`
        }
        tono={esVer ? 'primary' : 'danger'}
        textoConfirmar={esVer ? 'Ver preguntas' : 'Sí, eliminar'}
        sesion={sesion}
        onSesionExpirada={onSesionExpirada}
        onCancelar={() => setModalAccion(null)}
        onConfirmado={() => {
          if (!modalAccion) return undefined
          return esVer ? onVerPrevia(modalAccion.cuestionario.id) : eliminar(modalAccion.cuestionario.id)
        }}
      />
    </div>
  )
}

function preguntaCompleta(p) {
  return (
    Boolean(p.enunciado.trim()) &&
    p.opciones.length >= MIN_OPCIONES &&
    p.opciones.length <= MAX_OPCIONES &&
    p.opciones.every((o) => o.trim()) &&
    p.correcta_index >= 0 &&
    p.correcta_index < p.opciones.length
  )
}

const MATERIA_CHIPS = MATERIAS_COMUNES.filter((m) => m !== 'Otro')

function Editor({ inicial, sesion, onSesionExpirada, onDirtyChange, onCerrar }) {
  const [form, setForm] = useState(inicial.form)
  const [base, setBase] = useState(inicial.base)
  const [guardando, setGuardando] = useState(false)
  const [errores, setErrores] = useState([])
  const [aviso, setAviso] = useState(null)
  const [confirmarSalida, setConfirmarSalida] = useState(false)
  const [confirmarGuardar, setConfirmarGuardar] = useState(false)
  const [confirmarBorrarPreguntaClave, setConfirmarBorrarPreguntaClave] = useState(null)
  const arribaRef = useRef(null)
  const editorRootRef = useRef(null)
  const readinessBarRef = useRef(null)
  const readinessInitRef = useRef(false)
  const knownKeysRef = useRef(new Set(inicial.form.preguntas.map((p) => p.clave)))

  useEntrance(editorRootRef, { y: 10, duration: DURATION.normal, ease: EASE.out }, [])

  const sucio = JSON.stringify(haciaApi(form)) !== base

  useEffect(() => {
    onDirtyChange(sucio)
  }, [sucio, onDirtyChange])

  const estadoPreguntas = useMemo(() => form.preguntas.map((p) => preguntaCompleta(p)), [form.preguntas])
  const preguntasListas = useMemo(() => estadoPreguntas.filter(Boolean).length, [estadoPreguntas])
  const progresoPct = form.preguntas.length > 0 ? Math.round((preguntasListas / form.preguntas.length) * 100) : 0
  const temasUnicos = useMemo(
    () => [...new Set(form.preguntas.map((p) => p.tema.trim()).filter(Boolean))],
    [form.preguntas]
  )
  const duracionEstimadaMin = Math.max(1, Math.ceil((form.preguntas.length * 25) / 60))

  // Smooth readiness progress bar scaleX animation.
  useLayoutEffect(() => {
    const bar = readinessBarRef.current
    if (!bar) return undefined
    const targetScale = progresoPct / 100
    if (!readinessInitRef.current || prefersReducedMotion()) {
      readinessInitRef.current = true
      utils.set(bar, { scaleX: targetScale })
      return undefined
    }
    const anim = animate(bar, {
      scaleX: targetScale,
      duration: DURATION.normal,
      ease: EASE.out,
    })
    return () => {
      try {
        anim.cancel()
      } catch {
        // ignore
      }
    }
  }, [progresoPct])

  // Slide-in animation only for newly added / duplicated question cards.
  useLayoutEffect(() => {
    const nuevos = []
    for (const p of form.preguntas) {
      if (!knownKeysRef.current.has(p.clave)) {
        knownKeysRef.current.add(p.clave)
        nuevos.push(p.clave)
      }
    }
    if (!nuevos.length || prefersReducedMotion()) return undefined
    const root = editorRootRef.current
    if (!root) return undefined
    const nodes = []
    root.querySelectorAll('[data-pregunta-clave]').forEach((el) => {
      if (nuevos.includes(el.getAttribute('data-pregunta-clave'))) nodes.push(el)
    })
    if (!nodes.length) return undefined
    const anim = animate(nodes, {
      opacity: [0, 1],
      translateY: [14, 0],
      scale: [0.985, 1],
      duration: DURATION.normal,
      ease: EASE.out,
      onComplete: utils.cleanInlineStyles,
    })
    return () => {
      try {
        anim.revert()
      } catch {
        // ignore
      }
    }
  }, [form.preguntas])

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

  function irAPregunta(indice) {
    const el = document.getElementById(`pregunta-${indice}`)
    if (!el) return
    el.scrollIntoView({ behavior: 'smooth', block: 'start' })
    pulseElement(el, { scale: 1.012, duration: 280 })
  }

  function agregarPregunta() {
    if (form.preguntas.length >= MAX_PREGUNTAS) return
    const nuevoIndice = form.preguntas.length
    setForm((f) => (f.preguntas.length >= MAX_PREGUNTAS ? f : { ...f, preguntas: [...f.preguntas, preguntaVacia()] }))
    setTimeout(() => irAPregunta(nuevoIndice), 40)
  }

  function duplicarPregunta(indice) {
    if (form.preguntas.length >= MAX_PREGUNTAS) return
    const destino = indice + 1
    setForm((f) => {
      if (f.preguntas.length >= MAX_PREGUNTAS) return f
      const orig = f.preguntas[indice]
      const copia = {
        clave: nuevaClave(),
        enunciado: orig.enunciado,
        opciones: [...orig.opciones],
        correcta_index: orig.correcta_index,
        tema: orig.tema,
      }
      const preguntas = [...f.preguntas.slice(0, destino), copia, ...f.preguntas.slice(destino)]
      return { ...f, preguntas }
    })
    setTimeout(() => irAPregunta(destino), 40)
  }

  function solicitarQuitarPregunta(indice) {
    if (form.preguntas.length <= 1) return
    const p = form.preguntas[indice]
    const tieneTexto = Boolean(p.enunciado.trim() || p.opciones.some((o) => o.trim()))
    if (tieneTexto) {
      setConfirmarBorrarPreguntaClave(p.clave)
    } else {
      quitarPregunta(indice)
    }
  }

  function quitarPregunta(indice) {
    setConfirmarBorrarPreguntaClave(null)
    setForm((f) => (f.preguntas.length <= 1 ? f : { ...f, preguntas: f.preguntas.filter((_, i) => i !== indice) }))
  }

  function mover(indice, delta) {
    const destino = indice + delta
    if (destino < 0 || destino >= form.preguntas.length) return
    setForm((f) => {
      const target = indice + delta
      if (target < 0 || target >= f.preguntas.length) return f
      const preguntas = [...f.preguntas]
      ;[preguntas[indice], preguntas[target]] = [preguntas[target], preguntas[indice]]
      return { ...f, preguntas }
    })
    setTimeout(() => {
      const el = document.getElementById(`pregunta-${destino}`)
      if (el) pulseElement(el, { scale: 1.012, duration: 280 })
    }, 30)
  }

  async function ejecutarGuardado({ propagarError = false } = {}) {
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
      if (propagarError) throw err
      setAviso({ texto: err.message, ok: false })
      arribaRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' })
    } finally {
      setGuardando(false)
    }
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
    if (form.id !== null) {
      setConfirmarGuardar(true)
      return
    }
    await ejecutarGuardado()
  }

  function volver() {
    if (sucio) {
      setConfirmarSalida(true)
      arribaRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' })
    } else {
      onCerrar()
    }
  }

  return (
    <>
      <form ref={editorRootRef} onSubmit={guardar} noValidate className="flex flex-col gap-6">
        <div ref={arribaRef} className="scroll-mt-6">
          <SubViewHeader
            backLabel="Volver a cuestionarios"
            onBack={volver}
            title={form.id ? 'Editar cuestionario' : 'Estudio de cuestionarios'}
            badges={sucio ? <Badge tone="warning">Cambios sin guardar</Badge> : null}
            subtitle={
              form.id
                ? 'Actualiza los datos generales, el orden o la respuesta correcta de cada pregunta.'
                : 'Diseña tus preguntas con vista del mapa completo, temas detectados y estado de preparación.'
            }
            actions={
              <Button type="submit" disabled={guardando} className="whitespace-nowrap">
                {guardando ? 'Guardando...' : 'Guardar cuestionario'}
              </Button>
            }
          />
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

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
        {/* Left Sticky Sidebar: Mapa del Cuestionario */}
        <aside className="lg:col-span-4 lg:sticky lg:top-6 flex flex-col gap-4">
          <div className="bg-surface border border-line rounded-lg overflow-hidden">
            <div className="h-1 bg-ochre" />
            <div className="bg-moss-900 text-paper px-5 py-4 flex flex-col gap-2">
              <span className="text-[11px] font-medium uppercase tracking-widest text-paper/70">
                Mapa del cuestionario
              </span>
              <p className="font-display text-xl font-medium text-paper leading-snug break-words">
                {form.titulo.trim() || 'Cuestionario sin título'}
              </p>
              {form.materia.trim() && (
                <span className="inline-flex items-center self-start rounded-md border border-ochre/40 bg-ochre/20 px-2 py-0.5 text-xs font-medium text-ochre-50">
                  {form.materia.trim()}
                </span>
              )}
            </div>

            <div className="px-5 py-4 flex flex-col gap-4">
              <div className="flex flex-col gap-1.5">
                <div className="flex items-center justify-between text-xs">
                  <span className="font-medium text-ink tnum">
                    {preguntasListas} de {form.preguntas.length}{' '}
                    {form.preguntas.length === 1 ? 'pregunta lista' : 'preguntas listas'}
                  </span>
                  <span className="text-ink-muted tnum font-semibold">{progresoPct}%</span>
                </div>
                <div className="h-2 w-full rounded-full bg-paper border border-line overflow-hidden">
                  <div
                    ref={readinessBarRef}
                    className={`h-full w-full transition-colors ${progresoPct === 100 ? 'bg-moss-500' : 'bg-ochre'}`}
                    style={{ transformOrigin: 'left' }}
                  />
                </div>
              </div>

              <div className="flex items-center justify-between gap-2 rounded-lg border border-line bg-paper/60 px-3 py-2 text-xs">
                <span className="inline-flex items-center gap-1.5 text-ink-muted">
                  <Clock size={13} className="text-moss-600" />
                  Duración estimada
                </span>
                <span className="font-semibold text-ink tnum">~{duracionEstimadaMin} min</span>
              </div>

              <div className="flex flex-col gap-1.5">
                <span className="text-xs font-medium text-ink-muted flex items-center gap-1.5">
                  <Tag size={12} className="text-ink-faint" />
                  Temas detectados ({temasUnicos.length})
                </span>
                {temasUnicos.length > 0 ? (
                  <div className="flex flex-wrap gap-1.5">
                    {temasUnicos.map((tema) => (
                      <Badge key={tema} tone="moss">
                        {tema}
                      </Badge>
                    ))}
                  </div>
                ) : (
                  <p className="text-xs text-ink-faint">
                    Etiqueta el tema en cada pregunta para activar el diagnóstico por tema.
                  </p>
                )}
              </div>
            </div>
          </div>

          <Card title={`Preguntas (${form.preguntas.length}/${MAX_PREGUNTAS})`} bodyClassName="p-3 gap-2">
            <nav aria-label="Navegador de preguntas" className="flex flex-col gap-1 max-h-[320px] overflow-y-auto pr-0.5">
              {form.preguntas.map((p, idx) => {
                const lista = estadoPreguntas[idx]
                return (
                  <button
                    key={p.clave}
                    type="button"
                    onClick={() => irAPregunta(idx)}
                    className="w-full text-left rounded-lg border border-transparent hover:border-line hover:bg-paper/80 px-2.5 py-2 flex items-center gap-2.5 transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-moss-300"
                  >
                    <span
                      className={`w-6 h-6 rounded-md text-xs font-semibold tnum flex items-center justify-center shrink-0 ${
                        lista
                          ? 'bg-moss-50 text-moss-700 border border-moss-200'
                          : 'bg-ochre-50 text-ochre-700 border border-ochre/40'
                      }`}
                    >
                      {idx + 1}
                    </span>
                    <span
                      className={`flex-1 min-w-0 truncate text-xs ${
                        p.enunciado.trim() ? 'text-ink font-medium' : 'text-ink-faint italic'
                      }`}
                    >
                      {p.enunciado.trim() || 'Pregunta sin enunciado'}
                    </span>
                    {lista ? (
                      <CheckCircle2 size={14} className="text-moss-600 shrink-0" aria-label="Lista" />
                    ) : (
                      <span className="w-2 h-2 rounded-full bg-ochre shrink-0" aria-label="Incompleta" />
                    )}
                  </button>
                )
              })}
            </nav>

            <div className="border-t border-line pt-2.5">
              <Button
                variant="secondary"
                size="sm"
                full
                onClick={agregarPregunta}
                disabled={form.preguntas.length >= MAX_PREGUNTAS}
              >
                <Plus size={14} />
                Nueva pregunta
              </Button>
            </div>
          </Card>
        </aside>

        {/* Right Main Canvas */}
        <div className="lg:col-span-8 flex flex-col gap-5">
          <Card title="Datos generales">
            <div className="flex flex-col gap-4">
              <Field label="Título" help={`${form.titulo.length} / ${MAX_TITULO} caracteres`}>
                <Input
                  type="text"
                  maxLength={MAX_TITULO}
                  value={form.titulo}
                  onChange={campo('titulo')}
                  placeholder="Ej. Diagnóstico de consultas SQL"
                />
              </Field>

              <div className="flex flex-col gap-2">
                <Field label="Materia (opcional)">
                  <Input
                    type="text"
                    list="materias-comunes"
                    value={form.materia}
                    onChange={campo('materia')}
                    placeholder="Ej. Base de Datos"
                  />
                </Field>
                <datalist id="materias-comunes">
                  {MATERIAS_COMUNES.map((m) => (
                    <option key={m} value={m} />
                  ))}
                </datalist>
                <div className="flex flex-wrap items-center gap-1.5">
                  {MATERIA_CHIPS.map((m) => {
                    const activa = form.materia.trim().toLowerCase() === m.toLowerCase()
                    return (
                      <button
                        key={m}
                        type="button"
                        aria-pressed={activa}
                        onClick={() => setForm((f) => ({ ...f, materia: activa ? '' : m }))}
                        className={`rounded-md border px-2.5 py-1 text-xs font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-moss-300 ${
                          activa
                            ? 'bg-moss-500 text-white border-moss-500'
                            : 'bg-paper text-ink-muted border-line-strong hover:border-moss-400 hover:text-moss-700'
                        }`}
                      >
                        {m}
                      </button>
                    )
                  })}
                </div>
              </div>

              <Field label="Descripción (opcional)">
                <Textarea
                  value={form.descripcion}
                  onChange={campo('descripcion')}
                  placeholder="Breve resumen del objetivo o contenido de este cuestionario..."
                  className="min-h-16"
                />
              </Field>
            </div>
          </Card>

          <section className="flex flex-col gap-4">
            <div className="flex flex-col gap-1">
              <div className="flex flex-wrap items-baseline justify-between gap-2">
                <h3 className="text-base font-semibold text-ink tnum">Preguntas ({form.preguntas.length})</h3>
                <span className="text-xs text-ink-faint tnum">Máximo {MAX_PREGUNTAS} preguntas</span>
              </div>
              <p className="text-xs text-ink-muted">
                Haz clic en la letra (A, B, C o D) para marcar la respuesta correcta. Etiquetar el tema en cada pregunta
                habilita los diagnósticos y recomendaciones por tema.
              </p>
            </div>

            {form.preguntas.map((p, i) => {
              const completa = estadoPreguntas[i]
              return (
                <div
                  key={p.clave}
                  id={`pregunta-${i}`}
                  data-pregunta-clave={p.clave}
                  className={`scroll-mt-6 bg-surface border border-line border-l-4 rounded-lg ${
                    completa ? 'border-l-moss-600' : 'border-l-ochre'
                  }`}
                >
                  <div className="bg-paper/70 border-b border-line px-5 py-3 flex flex-wrap items-center justify-between gap-3 rounded-tr-lg">
                    <div className="flex flex-wrap items-center gap-2.5 flex-1 min-w-0">
                      <Badge tone={completa ? 'moss' : 'warning'} className="tnum font-semibold shrink-0">
                        Pregunta {i + 1}
                      </Badge>
                      <Input
                        type="text"
                        fullWidth={false}
                        aria-label={`Tema de la pregunta ${i + 1}`}
                        value={p.tema}
                        onChange={(event) => cambiarPregunta(i, { tema: event.target.value })}
                        placeholder="Tema (ej. JOINs, Ecuaciones)"
                        className="w-48 sm:w-56 py-1.5 text-xs bg-surface"
                      />
                    </div>

                    <span className="flex flex-wrap items-center gap-1 shrink-0">
                      <Button
                        variant="ghost"
                        size="sm"
                        onClick={() => mover(i, -1)}
                        disabled={i === 0}
                        aria-label="Subir pregunta"
                        title="Subir pregunta"
                      >
                        <ArrowUp size={14} />
                      </Button>
                      <Button
                        variant="ghost"
                        size="sm"
                        onClick={() => mover(i, 1)}
                        disabled={i === form.preguntas.length - 1}
                        aria-label="Bajar pregunta"
                        title="Bajar pregunta"
                      >
                        <ArrowDown size={14} />
                      </Button>
                      <Button
                        variant="ghost"
                        size="sm"
                        onClick={() => duplicarPregunta(i)}
                        disabled={form.preguntas.length >= MAX_PREGUNTAS}
                        aria-label={`Duplicar pregunta ${i + 1}`}
                        title="Duplicar pregunta"
                      >
                        <Copy size={14} />
                      </Button>
                      {confirmarBorrarPreguntaClave === p.clave ? (
                        <span className="inline-flex items-center gap-1.5 ml-1">
                          <span className="text-xs text-ink-muted">¿Eliminar?</span>
                          <Button variant="danger" size="sm" onClick={() => quitarPregunta(i)}>
                            Sí, eliminar
                          </Button>
                          <Button variant="secondary" size="sm" onClick={() => setConfirmarBorrarPreguntaClave(null)}>
                            Cancelar
                          </Button>
                        </span>
                      ) : (
                        <Button
                          variant="ghost"
                          size="sm"
                          disabled={form.preguntas.length <= 1}
                          onClick={() => solicitarQuitarPregunta(i)}
                          aria-label="Eliminar pregunta"
                          title="Eliminar pregunta"
                        >
                          <Trash2 size={14} />
                        </Button>
                      )}
                    </span>
                  </div>

                  <div className="p-5 flex flex-col gap-4">
                    <Field label="Enunciado">
                      <Textarea
                        value={p.enunciado}
                        onChange={(event) => cambiarPregunta(i, { enunciado: event.target.value })}
                        placeholder="Escribe aquí la pregunta que verán los estudiantes..."
                        className="min-h-16"
                      />
                    </Field>

                    <fieldset className="flex flex-col gap-2.5">
                      <div className="flex items-center justify-between gap-2">
                        <legend className="text-sm font-medium text-ink">Opciones de respuesta</legend>
                        <span className="text-xs text-ink-faint tnum">
                          {p.opciones.length} de {MAX_OPCIONES}
                        </span>
                      </div>

                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                        {p.opciones.map((opcion, j) => {
                          const letra = LETRAS_OPCION[j] || String(j + 1)
                          const esCorrecta = p.correcta_index === j
                          return (
                            <div
                              key={j}
                              className={`flex items-center gap-2.5 rounded-lg border px-3 py-2.5 transition-colors ${
                                esCorrecta
                                  ? 'border-moss-400 bg-moss-50/75 ring-1 ring-moss-300/60'
                                  : 'border-line-strong bg-surface hover:border-ink-faint'
                              }`}
                            >
                              <button
                                type="button"
                                onClick={() => cambiarPregunta(i, { correcta_index: j })}
                                aria-pressed={esCorrecta}
                                aria-label={`Marcar la opción ${letra} como correcta`}
                                title={esCorrecta ? 'Respuesta correcta' : `Marcar ${letra} como correcta`}
                                className={`w-8 h-8 rounded-md text-xs font-bold flex items-center justify-center shrink-0 transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-moss-300 ${
                                  esCorrecta
                                    ? 'bg-moss-600 text-white'
                                    : 'bg-paper border border-line-strong text-ink-muted hover:border-moss-400 hover:text-moss-700'
                                }`}
                              >
                                {letra}
                              </button>

                              <input
                                type="text"
                                aria-label={`Opción ${letra} de la pregunta ${i + 1}`}
                                value={opcion}
                                onChange={(event) => cambiarOpcion(i, j, event.target.value)}
                                placeholder={`Opción ${letra}`}
                                className="flex-1 min-w-0 bg-transparent text-sm text-ink placeholder:text-ink-faint focus:outline-none"
                              />

                              {esCorrecta && (
                                <span className="inline-flex items-center gap-1 rounded-md bg-moss-100 text-moss-800 px-1.5 py-0.5 text-[11px] font-medium shrink-0">
                                  <CheckCircle2 size={12} aria-hidden="true" />
                                  Correcta
                                </span>
                              )}

                              {p.opciones.length > MIN_OPCIONES && (
                                <button
                                  type="button"
                                  onClick={() => quitarOpcion(i, j)}
                                  aria-label={`Quitar la opción ${letra}`}
                                  className="p-1 text-ink-faint hover:text-danger rounded transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-moss-300 shrink-0"
                                >
                                  <X size={14} />
                                </button>
                              )}
                            </div>
                          )
                        })}
                      </div>

                      {p.opciones.length < MAX_OPCIONES && (
                        <div>
                          <Button variant="ghost" size="sm" onClick={() => agregarOpcion(i)}>
                            <Plus size={13} />
                            Añadir opción
                          </Button>
                        </div>
                      )}
                    </fieldset>
                  </div>
                </div>
              )
            })}

            <div className="border-t border-line pt-4 flex flex-wrap items-center justify-between gap-3">
              <Button
                variant="secondary"
                className="whitespace-nowrap"
                onClick={agregarPregunta}
                disabled={form.preguntas.length >= MAX_PREGUNTAS}
              >
                <Plus size={15} />
                Agregar pregunta
              </Button>
              <div className="flex flex-wrap items-center gap-2.5">
                <Button variant="secondary" className="whitespace-nowrap" onClick={volver} disabled={guardando}>
                  Cancelar
                </Button>
                <Button type="submit" className="whitespace-nowrap" disabled={guardando}>
                  {guardando ? 'Guardando...' : 'Guardar cuestionario'}
                </Button>
              </div>
            </div>
          </section>
        </div>
      </div>
    </form>

    <ConfirmarConPasswordModal
      abierto={confirmarGuardar}
      titulo="¿Guardar los cambios del cuestionario?"
      descripcion={`Se actualizarán las preguntas y respuestas de «${form.titulo.trim() || 'este cuestionario'}» para futuras partidas.`}
      tono="primary"
      textoConfirmar="Guardar cambios"
      sesion={sesion}
      onSesionExpirada={onSesionExpirada}
      onCancelar={() => setConfirmarGuardar(false)}
      onConfirmado={() => ejecutarGuardado({ propagarError: true })}
    />
  </>
  )
}

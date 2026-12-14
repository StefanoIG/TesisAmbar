import { useCallback, useEffect, useState } from 'react'
import { ArrowLeft, Plus, RefreshCw, X } from 'lucide-react'
import { enviarJson, formatearFecha, pedirJson } from '../api.js'
import Spinner from './Spinner.jsx'
import ProgresoPanel from './ProgresoPanel.jsx'
import CargaEstudiantes from './CargaEstudiantes.jsx'
import { Badge, Button, Card, CopyButton, EmptyState, Field, Input, Notice, Select, Table, THead, Th, TBody, Tr, Td } from './ui'

const CODIGO = 'font-display tracking-widest tnum'

export default function CursosTab({ sesion, onSesionExpirada }) {
  // vista: { tipo: 'lista' } | { tipo: 'form', curso? } | { tipo: 'detalle', id }
  const [vista, setVista] = useState({ tipo: 'lista' })
  const volver = () => setVista({ tipo: 'lista' })

  if (vista.tipo === 'form') {
    return <FormCurso curso={vista.curso} sesion={sesion} onSesionExpirada={onSesionExpirada} onListo={volver} onCancelar={volver} />
  }
  if (vista.tipo === 'detalle') {
    return <DetalleCurso id={vista.id} sesion={sesion} onSesionExpirada={onSesionExpirada} onVolver={volver} />
  }
  return (
    <ListaCursos
      sesion={sesion}
      onSesionExpirada={onSesionExpirada}
      onNuevo={() => setVista({ tipo: 'form' })}
      onEditar={(curso) => setVista({ tipo: 'form', curso })}
      onAbrir={(id) => setVista({ tipo: 'detalle', id })}
    />
  )
}

function ListaCursos({ sesion, onSesionExpirada, onNuevo, onEditar, onAbrir }) {
  const esAdmin = sesion.role === 'admin'
  const [cursos, setCursos] = useState(null)
  const [error, setError] = useState('')
  const [archivados, setArchivados] = useState(false)
  const [confirmando, setConfirmando] = useState(null)
  const [archivando, setArchivando] = useState(false)

  const cargar = useCallback(async () => {
    try {
      setCursos(
        await pedirJson(`/docente/cursos${archivados ? '?incluir_archivados=true' : ''}`, sesion, onSesionExpirada, 'No se pudieron cargar los cursos.')
      )
      setError('')
    } catch (err) {
      setError(err.message)
    }
  }, [archivados, sesion, onSesionExpirada])

  useEffect(() => {
    cargar()
  }, [cargar])

  async function archivar(id) {
    setArchivando(true)
    try {
      await enviarJson('DELETE', `/docente/cursos/${id}`, undefined, sesion, onSesionExpirada, 'No se pudo archivar el curso.')
      setConfirmando(null)
      await cargar()
    } catch (err) {
      setError(err.message)
    } finally {
      setArchivando(false)
    }
  }

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <label className="flex items-center gap-2 text-sm text-ink-muted">
          <input type="checkbox" checked={archivados} onChange={(e) => setArchivados(e.target.checked)} className="accent-moss-500" />
          Mostrar archivados
        </label>
        <Button onClick={onNuevo}>
          <Plus size={15} />
          Nuevo curso
        </Button>
      </div>

      {error && <Notice tone="danger">{error}</Notice>}
      {!cursos && !error && <Spinner label="Cargando cursos..." />}
      {cursos && cursos.length === 0 && (
        <EmptyState title="Todavía no tienes cursos">
          Crea un curso para obtener un código de inscripción que tus estudiantes puedan usar, o carga a todo el grupo con un Excel.
        </EmptyState>
      )}
      {cursos && cursos.length > 0 && (
        <Table>
          <THead>
            <Th>Curso</Th>
            <Th>Paralelo</Th>
            <Th>Período</Th>
            {esAdmin && <Th>Docente</Th>}
            <Th align="right">Estudiantes</Th>
            <Th>Código</Th>
            <Th>Estado</Th>
            <Th />
          </THead>
          <TBody>
            {cursos.map((c) => (
              <Tr key={c.id}>
                <Td className="font-medium">{c.nombre}</Td>
                <Td>{c.paralelo || '--'}</Td>
                <Td>{c.periodo || '--'}</Td>
                {esAdmin && <Td>{c.docente || '--'}</Td>}
                <Td align="right" numeric>
                  {c.estudiantes}
                </Td>
                <Td>
                  <span className="inline-flex items-center gap-2">
                    <span className={`${CODIGO} text-base`}>{c.codigo_inscripcion}</span>
                    <CopyButton texto={c.codigo_inscripcion} label={`Copiar código de ${c.nombre}`} variant="ghost" />
                  </span>
                </Td>
                <Td>
                  <Badge tone={c.activo ? 'moss' : 'neutral'}>{c.activo ? 'Activo' : 'Archivado'}</Badge>
                </Td>
                <Td align="right">
                  {confirmando === c.id ? (
                    <span className="inline-flex items-center gap-2">
                      <span className="text-xs text-ink-muted">¿Archivar este curso?</span>
                      <Button variant="danger" size="sm" disabled={archivando} onClick={() => archivar(c.id)}>
                        Sí, archivar
                      </Button>
                      <Button variant="secondary" size="sm" onClick={() => setConfirmando(null)}>
                        Cancelar
                      </Button>
                    </span>
                  ) : (
                    <span className="inline-flex items-center gap-2">
                      <Button variant="secondary" size="sm" onClick={() => onAbrir(c.id)}>
                        Abrir
                      </Button>
                      <Button variant="ghost" size="sm" onClick={() => onEditar(c)}>
                        Editar
                      </Button>
                      {c.activo && (
                        <Button variant="ghost" size="sm" onClick={() => setConfirmando(c.id)}>
                          Archivar
                        </Button>
                      )}
                    </span>
                  )}
                </Td>
              </Tr>
            ))}
          </TBody>
        </Table>
      )}
    </div>
  )
}

function FormCurso({ curso, sesion, onSesionExpirada, onListo, onCancelar }) {
  const esAdmin = sesion.role === 'admin'
  const [nombre, setNombre] = useState(curso?.nombre || '')
  const [paralelo, setParalelo] = useState(curso?.paralelo || '')
  const [periodo, setPeriodo] = useState(curso?.periodo || '')
  const [docenteId, setDocenteId] = useState(curso?.docente_id ? String(curso.docente_id) : '')
  const [docentes, setDocentes] = useState([])
  const [error, setError] = useState('')
  const [enviando, setEnviando] = useState(false)

  useEffect(() => {
    if (!esAdmin) return
    pedirJson('/admin/docentes', sesion, onSesionExpirada, 'No se pudieron cargar los docentes.')
      .then((data) => setDocentes(data.filter((d) => d.activo)))
      .catch((err) => setError(err.message))
  }, [esAdmin, sesion, onSesionExpirada])

  async function enviar(event) {
    event.preventDefault()
    if (!nombre.trim()) return setError('Ingresa el nombre del curso.')
    const body = { nombre: nombre.trim(), paralelo: paralelo.trim() || null, periodo: periodo.trim() || null }
    if (esAdmin && docenteId) body.docente_id = Number(docenteId)
    setEnviando(true)
    setError('')
    try {
      if (curso) await enviarJson('PUT', `/docente/cursos/${curso.id}`, body, sesion, onSesionExpirada, 'No se pudo guardar el curso.')
      else await enviarJson('POST', '/docente/cursos', body, sesion, onSesionExpirada, 'No se pudo crear el curso.')
      onListo()
    } catch (err) {
      setError(err.message)
      setEnviando(false)
    }
  }

  return (
    <div className="flex flex-col gap-4">
      <div>
        <Button variant="ghost" onClick={onCancelar}>
          <ArrowLeft size={15} />
          Volver a cursos
        </Button>
      </div>
      <Card title={curso ? `Editar ${curso.nombre}` : 'Nuevo curso'} description={curso ? undefined : 'Al crearlo se genera un código de inscripción automáticamente.'}>
        <form onSubmit={enviar} noValidate className="flex flex-col gap-4 max-w-md">
          <Field label="Nombre">
            <Input type="text" value={nombre} onChange={(e) => setNombre(e.target.value)} placeholder="Ej. Matemática 1" autoFocus />
          </Field>
          <Field label="Paralelo (opcional)">
            <Input type="text" value={paralelo} onChange={(e) => setParalelo(e.target.value)} placeholder="Ej. A" />
          </Field>
          <Field label="Período (opcional)">
            <Input type="text" value={periodo} onChange={(e) => setPeriodo(e.target.value)} placeholder="Ej. 2026-1" />
          </Field>
          {esAdmin && (
            <Field label="Docente" help={curso ? undefined : 'Si no eliges uno, el curso queda a tu nombre.'}>
              <Select value={docenteId} onChange={(e) => setDocenteId(e.target.value)}>
                <option value="">{curso ? 'Mantener el docente actual' : 'Yo mismo'}</option>
                {docentes.map((d) => (
                  <option key={d.id} value={d.id}>
                    {d.username} ({d.role})
                  </option>
                ))}
              </Select>
            </Field>
          )}
          {error && <Notice tone="danger">{error}</Notice>}
          <div className="flex gap-2">
            <Button type="submit" size="lg" disabled={enviando}>
              {enviando ? 'Guardando...' : curso ? 'Guardar cambios' : 'Crear curso'}
            </Button>
            <Button variant="secondary" size="lg" onClick={onCancelar} disabled={enviando}>
              Cancelar
            </Button>
          </div>
        </form>
      </Card>
    </div>
  )
}

function DetalleCurso({ id, sesion, onSesionExpirada, onVolver }) {
  const [curso, setCurso] = useState(null)
  const [estudiantes, setEstudiantes] = useState(null)
  const [error, setError] = useState('')
  const [accionError, setAccionError] = useState('')
  const [confirmaCodigo, setConfirmaCodigo] = useState(false)
  const [regenerando, setRegenerando] = useState(false)
  const [quitando, setQuitando] = useState(null) // student_id en confirmación
  const [seleccionado, setSeleccionado] = useState(null)

  const cargar = useCallback(async () => {
    try {
      const [c, e] = await Promise.all([
        pedirJson(`/docente/cursos/${id}`, sesion, onSesionExpirada, 'No se pudo cargar el curso.'),
        pedirJson(`/docente/cursos/${id}/estudiantes`, sesion, onSesionExpirada, 'No se pudieron cargar los estudiantes.'),
      ])
      setCurso(c)
      setEstudiantes(e)
      setError('')
    } catch (err) {
      setError(err.message)
    }
  }, [id, sesion, onSesionExpirada])

  useEffect(() => {
    cargar()
  }, [cargar])

  async function regenerar() {
    setRegenerando(true)
    setAccionError('')
    try {
      const data = await enviarJson('POST', `/docente/cursos/${id}/regenerar-codigo`, undefined, sesion, onSesionExpirada, 'No se pudo regenerar el código.')
      setCurso((actual) => ({ ...actual, ...data }))
      setConfirmaCodigo(false)
    } catch (err) {
      setAccionError(err.message)
    } finally {
      setRegenerando(false)
    }
  }

  async function quitar(studentId) {
    setAccionError('')
    try {
      await enviarJson('DELETE', `/docente/cursos/${id}/estudiantes/${encodeURIComponent(studentId)}`, undefined, sesion, onSesionExpirada, 'No se pudo quitar al estudiante.')
      setQuitando(null)
      if (seleccionado?.student_id === studentId) setSeleccionado(null)
      await cargar()
    } catch (err) {
      setAccionError(err.message)
    }
  }

  const volver = (
    <div>
      <Button variant="ghost" onClick={onVolver}>
        <ArrowLeft size={15} />
        Volver a cursos
      </Button>
    </div>
  )

  if (error) {
    return (
      <div className="flex flex-col gap-4">
        {volver}
        <Notice tone="danger">{error}</Notice>
      </div>
    )
  }
  if (!curso || !estudiantes) {
    return (
      <div className="flex flex-col gap-4">
        {volver}
        <Spinner label="Cargando curso..." />
      </div>
    )
  }

  return (
    <div className="flex flex-col gap-8">
      {volver}

      <header className="bg-surface border border-line rounded-lg p-6 flex flex-col gap-5">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="font-display text-2xl font-medium text-ink tracking-tight">{curso.nombre}</h2>
            <Badge tone={curso.activo ? 'moss' : 'neutral'}>{curso.activo ? 'Activo' : 'Archivado'}</Badge>
          </div>
          <p className="text-sm text-ink-muted mt-1">
            {[curso.paralelo && `Paralelo ${curso.paralelo}`, curso.periodo, curso.docente && `Docente: ${curso.docente}`]
              .filter(Boolean)
              .join(' · ') || 'Sin paralelo ni período'}
          </p>
        </div>

        <div>
          <p className="text-xs font-medium text-ink-muted uppercase tracking-wide">Código de inscripción</p>
          <div className="flex flex-wrap items-center gap-3 mt-1.5">
            <span className={`${CODIGO} text-4xl md:text-5xl font-medium text-ink`}>{curso.codigo_inscripcion}</span>
            <CopyButton texto={curso.codigo_inscripcion} label="Copiar código de inscripción" />
            {confirmaCodigo ? (
              <span className="inline-flex flex-wrap items-center gap-2">
                <span className="text-xs text-ink-muted">El código anterior dejará de funcionar. ¿Continuar?</span>
                <Button variant="danger" size="sm" onClick={regenerar} disabled={regenerando}>
                  {regenerando ? 'Regenerando...' : 'Sí, regenerar'}
                </Button>
                <Button variant="secondary" size="sm" onClick={() => setConfirmaCodigo(false)}>
                  Cancelar
                </Button>
              </span>
            ) : (
              <Button variant="ghost" size="sm" onClick={() => setConfirmaCodigo(true)} disabled={!curso.activo}>
                <RefreshCw size={13} />
                Regenerar código
              </Button>
            )}
          </div>
          <p className="text-xs text-ink-muted mt-2">Tus estudiantes lo ingresan en Mis cursos o al crear su cuenta.</p>
        </div>
      </header>

      {accionError && <Notice tone="danger">{accionError}</Notice>}

      <Card title={`Estudiantes (${estudiantes.length})`}>
        {estudiantes.length === 0 ? (
          <EmptyState title="Este curso aún no tiene estudiantes">
            Pídeles el código de inscripción o usa la carga masiva más abajo.
          </EmptyState>
        ) : (
          <Table>
            <THead>
              <Th>Nombre</Th>
              <Th>Usuario</Th>
              <Th>Cédula</Th>
              <Th>Correo</Th>
              <Th align="right">Intentos</Th>
              <Th align="right">Promedio</Th>
              <Th>Matrícula</Th>
              <Th />
            </THead>
            <TBody>
              {estudiantes.map((e) => (
                <Tr key={e.student_id} className={seleccionado?.student_id === e.student_id ? 'bg-moss-50/60' : ''}>
                  <Td>
                    <button
                      type="button"
                      onClick={() => setSeleccionado(e)}
                      className="font-medium text-ink hover:text-moss-700 text-left underline-offset-2 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-moss-300 rounded-sm"
                    >
                      {e.nombre}
                    </button>
                  </Td>
                  <Td>{e.usuario}</Td>
                  <Td numeric>{e.cedula || '--'}</Td>
                  <Td>{e.correo || '--'}</Td>
                  <Td align="right" numeric>
                    {e.intentos}
                  </Td>
                  <Td align="right" numeric>
                    {e.promedio}
                  </Td>
                  <Td numeric>{formatearFecha(e.fecha_matricula)}</Td>
                  <Td align="right">
                    {quitando === e.student_id ? (
                      <span className="inline-flex items-center gap-2">
                        <span className="text-xs text-ink-muted">¿Quitar del curso?</span>
                        <Button variant="danger" size="sm" onClick={() => quitar(e.student_id)}>
                          Sí, quitar
                        </Button>
                        <Button variant="secondary" size="sm" onClick={() => setQuitando(null)}>
                          Cancelar
                        </Button>
                      </span>
                    ) : (
                      <Button variant="ghost" size="sm" onClick={() => setQuitando(e.student_id)} aria-label={`Quitar a ${e.nombre} del curso`}>
                        Quitar
                      </Button>
                    )}
                  </Td>
                </Tr>
              ))}
            </TBody>
          </Table>
        )}
      </Card>

      {seleccionado && (
        <Card
          title={`Progreso de ${seleccionado.nombre}`}
          description={`@${seleccionado.usuario}`}
          actions={
            <Button variant="ghost" size="sm" onClick={() => setSeleccionado(null)} aria-label="Cerrar detalle">
              <X size={14} />
              Cerrar
            </Button>
          }
        >
          <ProgresoPanel sesion={sesion} onSesionExpirada={onSesionExpirada} studentId={seleccionado.student_id} />
        </Card>
      )}

      {curso.activo ? (
        <CargaEstudiantes curso={curso} sesion={sesion} onSesionExpirada={onSesionExpirada} onProcesado={cargar} />
      ) : (
        <Notice tone="warning">Este curso está archivado: no se pueden cargar estudiantes.</Notice>
      )}
    </div>
  )
}

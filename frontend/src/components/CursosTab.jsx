import { useCallback, useEffect, useRef, useState } from 'react'
import { KeyRound, Plus, RefreshCw, RotateCcw, X } from 'lucide-react'
import { enviarJson, formatearFecha, pedirJson } from '../api.js'
import { etiquetaRol } from '../formatters.js'
import Spinner from './Spinner.jsx'
import ProgresoPanel from './ProgresoPanel.jsx'
import CargaEstudiantes from './CargaEstudiantes.jsx'
import {
  Badge,
  Button,
  Card,
  CopyButton,
  EmptyState,
  Field,
  FormFooter,
  Input,
  Notice,
  SearchInput,
  Select,
  SubViewHeader,
  Switch,
  Table,
  THead,
  Th,
  TBody,
  Tr,
  Td,
} from './ui'

const CODIGO = 'font-display tracking-widest tnum'

export default function CursosTab({ sesion, onSesionExpirada, onCredencialesPendientes }) {
  // vista: { tipo: 'lista' } | { tipo: 'form', curso? } | { tipo: 'detalle', id }
  const [vista, setVista] = useState({ tipo: 'lista' })
  const [credencialesPendientes, setCredencialesPendientes] = useState(false)

  const actualizarPendientes = useCallback(
    (valor) => {
      const pendiente = Boolean(valor)
      setCredencialesPendientes(pendiente)
      onCredencialesPendientes?.(pendiente)
    },
    [onCredencialesPendientes]
  )

  const volver = () => {
    if (
      credencialesPendientes &&
      !window.confirm(
        'Aún no descargas las credenciales de los estudiantes cargados. Solo se pueden bajar una vez. ¿Salir sin descargar?'
      )
    ) {
      return
    }
    actualizarPendientes(false)
    setVista({ tipo: 'lista' })
  }

  if (vista.tipo === 'form') {
    return <FormCurso curso={vista.curso} sesion={sesion} onSesionExpirada={onSesionExpirada} onListo={volver} onCancelar={volver} />
  }
  if (vista.tipo === 'detalle') {
    return (
      <DetalleCurso
        id={vista.id}
        sesion={sesion}
        onSesionExpirada={onSesionExpirada}
        onVolver={volver}
        onCredencialesPendientes={actualizarPendientes}
      />
    )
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
  const [cargando, setCargando] = useState(false)
  const [error, setError] = useState('')
  const [archivados, setArchivados] = useState(false)
  const [confirmando, setConfirmando] = useState(null)
  const [ocupadoId, setOcupadoId] = useState(null)

  const cargar = useCallback(async () => {
    setCargando(true)
    try {
      const qs = archivados ? '?incluir_archivados=true' : '?incluir_archivados=false'
      setCursos(await pedirJson(`/docente/cursos${qs}`, sesion, onSesionExpirada, 'No se pudieron cargar los cursos.'))
      setError('')
    } catch (err) {
      setError(err.message)
    } finally {
      setCargando(false)
    }
  }, [archivados, sesion, onSesionExpirada])

  useEffect(() => {
    cargar()
  }, [cargar])

  async function archivar(id) {
    setOcupadoId(id)
    try {
      await enviarJson('DELETE', `/docente/cursos/${id}`, undefined, sesion, onSesionExpirada, 'No se pudo archivar el curso.')
      setConfirmando(null)
      await cargar()
    } catch (err) {
      setError(err.message)
    } finally {
      setOcupadoId(null)
    }
  }

  async function restaurar(id) {
    setOcupadoId(id)
    setError('')
    try {
      await enviarJson('POST', `/docente/cursos/${id}/restaurar`, undefined, sesion, onSesionExpirada, 'No se pudo restaurar el curso.')
      await cargar()
    } catch (err) {
      setError(err.message)
    } finally {
      setOcupadoId(null)
    }
  }

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <div className="inline-flex items-center gap-2.5 rounded-lg border border-line bg-surface px-3 py-1.5">
            <Switch checked={archivados} onChange={setArchivados} label="Mostrar cursos archivados" />
            <span className="text-sm text-ink-muted">Mostrar archivados</span>
          </div>
          {cargando && cursos !== null && <Spinner label="Actualizando..." />}
        </div>
        <Button onClick={onNuevo}>
          <Plus size={15} />
          Nuevo curso
        </Button>
      </div>

      {error && <Notice tone="danger">{error}</Notice>}
      {!cursos && !error && <Spinner label="Cargando cursos..." />}
      {cursos && cursos.length === 0 && (
        <EmptyState title={archivados ? 'Todavía no tienes cursos' : 'No tienes cursos activos'}>
          {archivados
            ? 'Crea un curso para obtener un código de inscripción que tus estudiantes puedan usar, o carga a todo el grupo con un Excel.'
            : 'Crea un curso nuevo o marca "Mostrar archivados" arriba si quieres ver y restaurar cursos archivados.'}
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
            {cursos.map((c) => {
              const ocupado = ocupadoId === c.id
              return (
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
                        <Button variant="danger" size="sm" disabled={ocupado} onClick={() => archivar(c.id)}>
                          {ocupado ? 'Archivando...' : 'Sí, archivar'}
                        </Button>
                        <Button variant="secondary" size="sm" disabled={ocupado} onClick={() => setConfirmando(null)}>
                          Cancelar
                        </Button>
                      </span>
                    ) : (
                      <span className="inline-flex items-center gap-2">
                        <Button variant="secondary" size="sm" onClick={() => onAbrir(c.id)} disabled={ocupado}>
                          Abrir
                        </Button>
                        <Button variant="ghost" size="sm" onClick={() => onEditar(c)} disabled={ocupado}>
                          Editar
                        </Button>
                        {c.activo ? (
                          <Button variant="ghost" size="sm" onClick={() => setConfirmando(c.id)} disabled={ocupado}>
                            Archivar
                          </Button>
                        ) : (
                          <Button variant="secondary" size="sm" onClick={() => restaurar(c.id)} disabled={ocupado}>
                            <RotateCcw size={13} />
                            {ocupado ? 'Restaurando...' : 'Restaurar'}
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
    <div className="flex flex-col gap-6 max-w-2xl">
      <SubViewHeader
        backLabel="Volver a cursos"
        onBack={onCancelar}
        title={curso ? 'Editar curso' : 'Nuevo curso'}
        subtitle={
          curso
            ? `Actualiza la información general de ${curso.nombre}.`
            : 'Al crearlo se generará automáticamente un código de inscripción para compartir con tus estudiantes.'
        }
      />

      <Card>
        <form onSubmit={enviar} noValidate className="flex flex-col gap-5">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <Field label="Nombre del curso" className="sm:col-span-2">
              <Input
                type="text"
                value={nombre}
                onChange={(e) => setNombre(e.target.value)}
                placeholder="Ej. Matemática 1"
                autoFocus
              />
            </Field>
            <Field label="Paralelo (opcional)">
              <Input type="text" value={paralelo} onChange={(e) => setParalelo(e.target.value)} placeholder="Ej. A" />
            </Field>
            <Field label="Período académico (opcional)">
              <Input type="text" value={periodo} onChange={(e) => setPeriodo(e.target.value)} placeholder="Ej. 2026-1" />
            </Field>
            {esAdmin && (
              <Field
                label="Docente responsable"
                help={curso ? undefined : 'Si no eliges uno, el curso queda asignado a tu cuenta.'}
                className="sm:col-span-2"
              >
                <Select value={docenteId} onChange={(e) => setDocenteId(e.target.value)}>
                  <option value="">{curso ? 'Mantener el docente actual' : 'Yo mismo'}</option>
                  {docentes.map((d) => (
                    <option key={d.id} value={d.id}>
                      {d.nombre ? `${d.nombre} (@${d.username})` : `@${d.username}`} · {etiquetaRol(d.role)}
                    </option>
                  ))}
                </Select>
              </Field>
            )}
          </div>

          {error && <Notice tone="danger">{error}</Notice>}

          <FormFooter>
            <Button variant="secondary" onClick={onCancelar} disabled={enviando}>
              Cancelar
            </Button>
            <Button type="submit" disabled={enviando}>
              {enviando ? 'Guardando...' : curso ? 'Guardar cambios' : 'Crear curso'}
            </Button>
          </FormFooter>
        </form>
      </Card>
    </div>
  )
}

function DetalleCurso({ id, sesion, onSesionExpirada, onVolver, onCredencialesPendientes }) {
  const [curso, setCurso] = useState(null)
  const [estudiantes, setEstudiantes] = useState(null)
  const [busqueda, setBusqueda] = useState('')
  const [error, setError] = useState('')
  const [accionError, setAccionError] = useState('')
  const [confirmaCodigo, setConfirmaCodigo] = useState(false)
  const [regenerando, setRegenerando] = useState(false)
  const [quitando, setQuitando] = useState(null) // student_id en confirmación
  const [quitandoCargando, setQuitandoCargando] = useState(false)
  const [confirmaReset, setConfirmaReset] = useState(null) // student_id en confirmación
  const [reseteando, setReseteando] = useState(false)
  const [claveTemporal, setClaveTemporal] = useState(null) // { nombre, usuario, password_temporal }
  const [seleccionado, setSeleccionado] = useState(null)
  const progresoRef = useRef(null)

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

  function seleccionarEstudiante(est) {
    setSeleccionado(est)
    setTimeout(() => {
      progresoRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' })
    }, 50)
  }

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
    setQuitandoCargando(true)
    setAccionError('')
    try {
      await enviarJson('DELETE', `/docente/cursos/${id}/estudiantes/${encodeURIComponent(studentId)}`, undefined, sesion, onSesionExpirada, 'No se pudo quitar al estudiante.')
      setQuitando(null)
      if (seleccionado?.student_id === studentId) setSeleccionado(null)
      await cargar()
    } catch (err) {
      setAccionError(err.message)
    } finally {
      setQuitandoCargando(false)
    }
  }

  async function restablecerClave(est) {
    setReseteando(true)
    setAccionError('')
    try {
      const data = await enviarJson(
        'POST',
        `/docente/estudiantes/${encodeURIComponent(est.student_id)}/reset-password`,
        undefined,
        sesion,
        onSesionExpirada,
        'No se pudo restablecer la contraseña.'
      )
      setConfirmaReset(null)
      setClaveTemporal({
        nombre: est.nombre,
        usuario: data?.usuario || est.usuario,
        password_temporal: data?.password_temporal || '',
      })
    } catch (err) {
      setAccionError(err.message)
    } finally {
      setReseteando(false)
    }
  }

  if (error) {
    return (
      <div className="flex flex-col gap-4">
        <SubViewHeader backLabel="Volver a cursos" onBack={onVolver} />
        <Notice tone="danger">{error}</Notice>
      </div>
    )
  }
  if (!curso || !estudiantes) {
    return (
      <div className="flex flex-col gap-4">
        <SubViewHeader backLabel="Volver a cursos" onBack={onVolver} />
        <Spinner label="Cargando curso..." />
      </div>
    )
  }

  const filtro = busqueda.trim().toLowerCase()
  const filtrados = estudiantes.filter(
    (e) =>
      !filtro ||
      (e.nombre || '').toLowerCase().includes(filtro) ||
      (e.usuario || '').toLowerCase().includes(filtro) ||
      (e.cedula || '').toLowerCase().includes(filtro)
  )

  const subtituloCurso =
    [curso.paralelo && `Paralelo ${curso.paralelo}`, curso.periodo, curso.docente && `Docente: ${curso.docente}`]
      .filter(Boolean)
      .join(' · ') || 'Sin paralelo ni período'

  return (
    <div className="flex flex-col gap-6">
      <SubViewHeader
        backLabel="Volver a cursos"
        onBack={onVolver}
        title={curso.nombre}
        badges={<Badge tone={curso.activo ? 'moss' : 'neutral'}>{curso.activo ? 'Activo' : 'Archivado'}</Badge>}
        subtitle={subtituloCurso}
      />

      <Card bodyClassName="px-6 py-5 gap-2">
        <p className="text-xs font-medium text-ink-muted uppercase tracking-wide">Código de inscripción</p>
        <div className="flex flex-wrap items-center gap-3">
          <span className={`${CODIGO} text-4xl md:text-5xl font-medium text-ink`}>{curso.codigo_inscripcion}</span>
          <CopyButton texto={curso.codigo_inscripcion} label="Copiar código de inscripción" />
          {confirmaCodigo ? (
            <span className="inline-flex flex-wrap items-center gap-2">
              <span className="text-xs text-ink-muted">El código anterior dejará de funcionar. ¿Continuar?</span>
              <Button variant="danger" size="sm" onClick={regenerar} disabled={regenerando}>
                {regenerando ? 'Regenerando...' : 'Sí, regenerar'}
              </Button>
              <Button variant="secondary" size="sm" onClick={() => setConfirmaCodigo(false)} disabled={regenerando}>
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
        <p className="text-xs text-ink-muted">Tus estudiantes lo ingresan en Mis cursos o al crear su cuenta.</p>
      </Card>

      {accionError && <Notice tone="danger">{accionError}</Notice>}

      {claveTemporal && (
        <div className="border border-ochre/40 bg-ochre-50 rounded-lg p-5 flex flex-col gap-3" role="status">
          <div className="flex items-start justify-between gap-3">
            <div>
              <p className="text-sm font-semibold text-ink">
                Contraseña temporal generada para {claveTemporal.nombre} (@{claveTemporal.usuario})
              </p>
              <p className="text-xs text-ink-muted mt-1">
                Solo se muestra una vez. Entrégala al estudiante; deberá cambiarla al iniciar sesión.
              </p>
            </div>
            <Button variant="ghost" size="sm" onClick={() => setClaveTemporal(null)} aria-label="Cerrar aviso">
              <X size={14} />
            </Button>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <code className="font-mono text-sm font-semibold bg-surface border border-line rounded-md px-3 py-1.5 select-all">
              {claveTemporal.password_temporal}
            </code>
            <CopyButton texto={claveTemporal.password_temporal} label="Copiar contraseña temporal" />
          </div>
        </div>
      )}

      <Card title={`Estudiantes (${estudiantes.length})`}>
        {estudiantes.length === 0 ? (
          <EmptyState title="Este curso aún no tiene estudiantes">
            Comparte el código de inscripción o usa la carga masiva más abajo.
          </EmptyState>
        ) : (
          <>
            <SearchInput
              value={busqueda}
              onChange={setBusqueda}
              ariaLabel="Buscar estudiante"
              placeholder="Buscar por nombre, usuario o cédula..."
              className="max-w-sm"
            />

            {filtrados.length === 0 ? (
              <EmptyState>Sin coincidencias para «{busqueda.trim()}».</EmptyState>
            ) : (
              <Table>
                <THead>
                  <Th>Estudiante</Th>
                  <Th>Cédula</Th>
                  <Th>Correo</Th>
                  <Th align="right">Intentos</Th>
                  <Th align="right">Promedio</Th>
                  <Th>Matrícula</Th>
                  <Th />
                </THead>
                <TBody>
                  {filtrados.map((e) => (
                    <Tr key={e.student_id} className={seleccionado?.student_id === e.student_id ? 'bg-moss-50/60' : ''}>
                      <Td>
                        <button
                          type="button"
                          onClick={() => seleccionarEstudiante(e)}
                          className="font-medium text-ink hover:text-moss-700 text-left underline-offset-2 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-moss-300 rounded-sm"
                        >
                          {e.nombre}
                        </button>
                        <span className="block text-xs text-ink-muted">@{e.usuario}</span>
                      </Td>
                      <Td numeric>{e.cedula || '--'}</Td>
                      <Td>{e.correo || '--'}</Td>
                      <Td align="right" numeric>
                        {e.intentos}
                      </Td>
                      <Td align="right" numeric>
                        {e.intentos > 0 ? Number(e.promedio).toFixed(1) : '--'}
                      </Td>
                      <Td numeric>{formatearFecha(e.fecha_matricula)}</Td>
                      <Td align="right">
                        {quitando === e.student_id ? (
                          <span className="inline-flex flex-wrap items-center justify-end gap-2">
                            <span className="text-xs text-ink-muted">¿Quitar del curso?</span>
                            <Button variant="danger" size="sm" disabled={quitandoCargando} onClick={() => quitar(e.student_id)}>
                              {quitandoCargando ? 'Quitando...' : 'Sí, quitar'}
                            </Button>
                            <Button variant="secondary" size="sm" disabled={quitandoCargando} onClick={() => setQuitando(null)}>
                              Cancelar
                            </Button>
                          </span>
                        ) : confirmaReset === e.student_id ? (
                          <span className="inline-flex flex-wrap items-center justify-end gap-2">
                            <span className="text-xs text-ink-muted">¿Generar nueva clave temporal?</span>
                            <Button variant="primary" size="sm" disabled={reseteando} onClick={() => restablecerClave(e)}>
                              {reseteando ? 'Generando...' : 'Sí, restablecer'}
                            </Button>
                            <Button variant="secondary" size="sm" disabled={reseteando} onClick={() => setConfirmaReset(null)}>
                              Cancelar
                            </Button>
                          </span>
                        ) : (
                          <span className="inline-flex flex-wrap items-center justify-end gap-1.5">
                            <Button
                              variant="ghost"
                              size="sm"
                              onClick={() => {
                                setQuitando(null)
                                setConfirmaReset(e.student_id)
                              }}
                              aria-label={`Restablecer clave de ${e.nombre}`}
                            >
                              <KeyRound size={13} />
                              Restablecer clave
                            </Button>
                            <Button
                              variant="ghost"
                              size="sm"
                              onClick={() => {
                                setConfirmaReset(null)
                                setQuitando(e.student_id)
                              }}
                              aria-label={`Quitar a ${e.nombre} del curso`}
                            >
                              Quitar
                            </Button>
                          </span>
                        )}
                      </Td>
                    </Tr>
                  ))}
                </TBody>
              </Table>
            )}
          </>
        )}
      </Card>

      {seleccionado && (
        <div ref={progresoRef} className="scroll-mt-6">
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
        </div>
      )}

      {curso.activo ? (
        <CargaEstudiantes
          curso={curso}
          sesion={sesion}
          onSesionExpirada={onSesionExpirada}
          onProcesado={cargar}
          onCredencialesPendientes={onCredencialesPendientes}
        />
      ) : (
        <Notice tone="warning">Este curso está archivado: no se pueden cargar estudiantes.</Notice>
      )}
    </div>
  )
}

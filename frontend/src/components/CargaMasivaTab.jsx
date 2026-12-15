import { useLayoutEffect, useRef, useState } from 'react'
import { ChevronDown, ChevronRight, Download, FileSpreadsheet, Upload } from 'lucide-react'
import { API_BASE, descargarArchivo, fetchConSesion, mensajeDeError } from '../api.js'
import { animate, DURATION, EASE, prefersReducedMotion, useEntrance } from '../motion.js'
import Spinner from './Spinner.jsx'
import StatTile from './StatTile.jsx'
import CursoSelect, { useCursoFiltro } from './CursoSelect.jsx'
import { Badge, Button, Card, FOCUS_RING, Notice, Table, THead, Th, TBody, Tr, Td } from './ui'

const MAX_BYTES = 5 * 1024 * 1024

const PASOS = [
  { titulo: 'Descarga la plantilla', texto: 'Archivo Excel con la hoja Resultados e instrucciones listas.' },
  { titulo: 'Completa las calificaciones', texto: 'Una fila por intento, usando usuario o cédula. Máximo 5 MB.' },
  { titulo: 'Sube el archivo', texto: 'Aceptamos .xlsx o .csv con las mismas columnas.' },
]

const COLUMNAS = [
  { nombre: 'usuario', requisito: 'obligatorio-par', detalle: 'Usuario del estudiante (basta con indicar usuario o cédula)', ejemplo: 'mperez' },
  { nombre: 'cedula', requisito: 'obligatorio-par', detalle: 'Cédula de 10 dígitos (opcional si ya indicaste usuario)', ejemplo: '1710034065' },
  { nombre: 'materia', requisito: 'obligatorio', detalle: 'Nombre de la asignatura', ejemplo: 'Matemáticas' },
  { nombre: 'tema', requisito: 'obligatorio', detalle: 'Tema evaluado en la actividad', ejemplo: 'Ecuaciones lineales' },
  { nombre: 'puntaje', requisito: 'obligatorio', detalle: 'Calificación numérica entre 0 y 100', ejemplo: '85' },
  { nombre: 'tiempo_respuesta', requisito: 'opcional', detalle: 'Tiempo promedio en segundos', ejemplo: '42.5' },
  { nombre: 'errores', requisito: 'opcional', detalle: 'Temas o errores separados por coma', ejemplo: 'Signos, Despeje' },
  { nombre: 'fecha', requisito: 'opcional', detalle: 'Fecha del intento (YYYY-MM-DD)', ejemplo: '2026-03-15' },
]

export default function CargaMasivaTab({ sesion, onSesionExpirada }) {
  const inputRef = useRef(null)
  const [archivo, setArchivo] = useState(null)
  const [arrastrando, setArrastrando] = useState(false)
  const [subiendo, setSubiendo] = useState(false)
  const [descargando, setDescargando] = useState(false)
  const [resultado, setResultado] = useState(null)
  const [error, setError] = useState('')
  const [mostrarColumnas, setMostrarColumnas] = useState(false)
  const { cursos, cursoId, setCursoId } = useCursoFiltro(sesion, onSesionExpirada)
  const uploadIconRef = useRef(null)
  const resultadoRef = useRef(null)
  const columnasRef = useRef(null)

  useLayoutEffect(() => {
    const icon = uploadIconRef.current
    if (!icon || prefersReducedMotion()) return undefined
    const anim = animate(icon, {
      translateY: arrastrando ? -5 : 0,
      scale: arrastrando ? 1.15 : 1,
      duration: DURATION.fast,
      ease: EASE.out,
    })
    return () => {
      try {
        anim.cancel()
      } catch {
        // ignore
      }
    }
  }, [arrastrando])

  useEntrance(resultadoRef, { y: 12, duration: DURATION.normal, ease: EASE.out, enabled: Boolean(resultado) }, [resultado])
  useEntrance(columnasRef, { y: 6, duration: DURATION.fast, ease: EASE.out, enabled: mostrarColumnas }, [mostrarColumnas])

  function elegir(file) {
    setError('')
    if (!file) {
      setArchivo(null)
      return
    }
    if (!/\.(xlsx|csv)$/i.test(file.name)) {
      setArchivo(null)
      setError('El archivo debe tener extensión .xlsx o .csv.')
      return
    }
    if (file.size > MAX_BYTES) {
      setArchivo(null)
      setError('El archivo supera el límite de 5 MB.')
      return
    }
    setArchivo(file)
  }

  function soltar(event) {
    event.preventDefault()
    setArrastrando(false)
    if (!subiendo) elegir(event.dataTransfer.files?.[0] || null)
  }

  async function bajarPlantilla() {
    setDescargando(true)
    setError('')
    try {
      await descargarArchivo('/docente/carga-masiva/plantilla', sesion.token, onSesionExpirada, 'plantilla_carga_resultados.xlsx')
    } catch (err) {
      setError(err.message)
    } finally {
      setDescargando(false)
    }
  }

  async function cargarArchivo() {
    if (!archivo) {
      setError('Selecciona un archivo primero.')
      return
    }
    const formData = new FormData()
    formData.append('archivo', archivo)
    setSubiendo(true)
    setError('')
    setResultado(null)
    try {
      const response = await fetchConSesion(
        `${API_BASE}/docente/carga-masiva${cursoId ? `?curso_id=${encodeURIComponent(cursoId)}` : ''}`,
        { method: 'POST', body: formData },
        sesion.token,
        onSesionExpirada
      )
      if (!response.ok) throw new Error(await mensajeDeError(response, 'No se pudo procesar el archivo.'))
      setResultado(await response.json())
      setArchivo(null)
      if (inputRef.current) inputRef.current.value = ''
    } catch (err) {
      setError(err.message)
    } finally {
      setSubiendo(false)
    }
  }

  return (
    <div className="flex flex-col gap-8">
      <Card
        title="Importar notas desde Excel o CSV"
        icon={FileSpreadsheet}
        description="Registra calificaciones de actividades o evaluaciones externas en el progreso de tus estudiantes."
      >
        <ol className="grid grid-cols-1 sm:grid-cols-3 gap-3">
          {PASOS.map((paso, i) => (
            <li key={paso.titulo} className="border border-line rounded-lg p-4 flex gap-3">
              <span className="font-display text-2xl text-clay-500 leading-none tnum">{i + 1}</span>
              <div>
                <p className="text-sm font-medium text-ink">{paso.titulo}</p>
                <p className="text-xs text-ink-muted mt-1">{paso.texto}</p>
              </div>
            </li>
          ))}
        </ol>

        <section className="flex flex-col gap-2.5">
          <button
            type="button"
            aria-expanded={mostrarColumnas}
            onClick={() => setMostrarColumnas((v) => !v)}
            className="inline-flex items-center gap-2 text-sm font-medium text-ink-muted hover:text-ink w-fit rounded-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-moss-300"
          >
            {mostrarColumnas ? <ChevronDown size={15} /> : <ChevronRight size={15} />}
            <span>Ver columnas esperadas del archivo</span>
            <Badge tone="neutral" className="tnum">
              {COLUMNAS.length}
            </Badge>
          </button>
          {mostrarColumnas && (
            <div ref={columnasRef}>
              <Table>
                <THead>
                  <Th>Columna</Th>
                  <Th>Requisito</Th>
                  <Th>Qué va aquí</Th>
                  <Th>Ejemplo</Th>
                </THead>
                <TBody>
                  {COLUMNAS.map((c) => (
                    <Tr key={c.nombre}>
                      <Td className="font-mono text-xs">{c.nombre}</Td>
                      <Td>
                        {c.requisito === 'obligatorio' ? (
                          <Badge tone="clay">Obligatoria</Badge>
                        ) : c.requisito === 'obligatorio-par' ? (
                          <Badge tone="warning">Usuario o cédula</Badge>
                        ) : (
                          <Badge>Opcional</Badge>
                        )}
                      </Td>
                      <Td>{c.detalle}</Td>
                      <Td className="font-mono text-xs text-ink-muted">{c.ejemplo}</Td>
                    </Tr>
                  ))}
                </TBody>
              </Table>
            </div>
          )}
        </section>

        <div className="flex flex-wrap items-end justify-between gap-4">
          <CursoSelect
            cursos={cursos}
            value={cursoId}
            onChange={setCursoId}
            label="Validar contra un curso (opcional)"
            help="Si eliges un curso, las filas de estudiantes no matriculados en él se reportan como error."
            className="max-w-sm w-full"
          />
          <Button variant="secondary" onClick={bajarPlantilla} disabled={descargando || subiendo}>
            <Download size={15} />
            {descargando ? 'Descargando...' : 'Descargar plantilla'}
          </Button>
        </div>

        <div
          onDragOver={(event) => {
            event.preventDefault()
            if (!subiendo) setArrastrando(true)
          }}
          onDragLeave={() => setArrastrando(false)}
          onDrop={soltar}
          className={`border border-dashed rounded-lg px-6 py-8 flex flex-col items-center text-center gap-3 transition-colors ${
            subiendo
              ? 'border-line bg-paper/60 opacity-60'
              : arrastrando
                ? 'border-moss-500 bg-moss-50'
                : 'border-line-strong bg-paper'
          }`}
        >
          <span ref={uploadIconRef} className="inline-flex">
            <Upload size={20} className={arrastrando ? 'text-moss-600' : 'text-ink-faint'} />
          </span>
          <p className="text-sm text-ink">
            {archivo ? (
              <>
                <span className="font-medium">{archivo.name}</span>{' '}
                <span className="text-ink-muted tnum">({Math.max(1, Math.round(archivo.size / 1024))} KB)</span>
              </>
            ) : (
              'Arrastra aquí tu archivo .xlsx o .csv'
            )}
          </p>
          <input
            ref={inputRef}
            id="archivo-importar-notas"
            type="file"
            accept=".xlsx,.csv"
            className="sr-only"
            disabled={subiendo}
            onChange={(event) => elegir(event.target.files?.[0] || null)}
          />
          <label
            htmlFor={subiendo ? undefined : 'archivo-importar-notas'}
            aria-disabled={subiendo || undefined}
            className={`rounded-lg border border-line-strong bg-surface px-3 py-1.5 text-sm font-medium text-ink ${FOCUS_RING} ${
              subiendo ? 'opacity-50 pointer-events-none cursor-not-allowed' : 'cursor-pointer hover:bg-paper'
            }`}
          >
            {archivo ? 'Elegir otro archivo' : 'Elegir archivo'}
          </label>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <Button onClick={cargarArchivo} size="lg" disabled={subiendo || !archivo}>
            <Upload size={15} />
            {subiendo ? 'Importando...' : 'Importar notas'}
          </Button>
          {subiendo && <Spinner label="Procesando calificaciones..." />}
        </div>

        {error && <Notice tone="danger">{error}</Notice>}
      </Card>

      {resultado && (
        <div ref={resultadoRef}>
          <Card title="Resultado de la importación">
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
              <StatTile label="Filas procesadas" value={resultado.total_filas} />
              <StatTile label="Exitosas" value={resultado.exitosas} />
              <StatTile label="Fallidas" value={resultado.fallidas} />
            </div>
            {resultado.errores && resultado.errores.length > 0 && (
              <div className="flex flex-col gap-2">
                <h4 className="text-sm font-semibold text-ink">Filas con errores</h4>
                <p className="text-xs text-ink-muted">
                  Corrige estas filas en tu archivo y vuelve a subirlo; las demás ya se registraron.
                </p>
                <Table>
                  <THead>
                    <Th>Fila</Th>
                    <Th>Motivo</Th>
                  </THead>
                  <TBody>
                    {resultado.errores.map((e, index) => (
                      <Tr key={index} tone="danger">
                        <Td numeric>{e.fila}</Td>
                        <Td>{e.motivo}</Td>
                      </Tr>
                    ))}
                  </TBody>
                </Table>
              </div>
            )}
          </Card>
        </div>
      )}
    </div>
  )
}

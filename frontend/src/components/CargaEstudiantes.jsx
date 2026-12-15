import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { AlertTriangle, CheckCircle2, ChevronDown, ChevronRight, Download, FileSpreadsheet, KeyRound, Upload } from 'lucide-react'
import { API_BASE, descargarArchivo, fetchConSesion, mensajeDeError } from '../api.js'
import { animate, DURATION, EASE, prefersReducedMotion, useEntrance } from '../motion.js'
import Spinner from './Spinner.jsx'
import StatTile from './StatTile.jsx'
import { Badge, Button, Card, FOCUS_RING, Notice, Table, THead, Th, TBody, Tr, Td } from './ui'

const PASOS = [
  { titulo: 'Descarga la plantilla', texto: 'Es un archivo de Excel con el formato exacto que se espera.' },
  { titulo: 'Completa la hoja Estudiantes', texto: 'Una fila por estudiante. Máximo 500 filas y 2 MB.' },
  { titulo: 'Sube el archivo', texto: 'Aceptamos .xlsx o .csv con las mismas columnas.' },
]

const COLUMNAS = [
  { nombre: 'cedula', requerida: true, detalle: '10 dígitos, cédula ecuatoriana válida', ejemplo: '0912345678' },
  { nombre: 'nombres', requerida: true, detalle: 'Nombres del estudiante', ejemplo: 'María Fernanda' },
  { nombre: 'apellidos', requerida: true, detalle: 'Apellidos del estudiante', ejemplo: 'Loor Zambrano' },
  { nombre: 'correo', requerida: false, detalle: 'Correo electrónico', ejemplo: 'mloor@correo.com' },
  { nombre: 'usuario', requerida: false, detalle: 'Si lo dejas vacío, se genera', ejemplo: 'mloor' },
]

function formatoSegundos(s) {
  return s < 60 ? `${s} s` : `${Math.floor(s / 60)} min ${s % 60} s`
}

export default function CargaEstudiantes({ curso, sesion, onSesionExpirada, onProcesado, onCredencialesPendientes }) {
  const inputRef = useRef(null)
  const [archivo, setArchivo] = useState(null)
  const [arrastrando, setArrastrando] = useState(false)
  const [subiendo, setSubiendo] = useState(false)
  const [segundos, setSegundos] = useState(0)
  const [bajandoPlantilla, setBajandoPlantilla] = useState(false)
  const [resultado, setResultado] = useState(null)
  const [error, setError] = useState('')
  const [credBajando, setCredBajando] = useState(false)
  const [credDescargadas, setCredDescargadas] = useState(false)
  const [credError, setCredError] = useState('')
  const [mostrarColumnas, setMostrarColumnas] = useState(false)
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

  const credencialesPendientes = Boolean(resultado?.credenciales_id && !credDescargadas)

  useEffect(() => {
    onCredencialesPendientes?.(credencialesPendientes)
  }, [credencialesPendientes, onCredencialesPendientes])

  useEffect(() => () => onCredencialesPendientes?.(false), [onCredencialesPendientes])

  // Cronómetro mientras sube: la carga de 500 filas puede tardar cerca de un minuto.
  useEffect(() => {
    if (!subiendo) return undefined
    setSegundos(0)
    const timer = setInterval(() => setSegundos((s) => s + 1), 1000)
    return () => clearInterval(timer)
  }, [subiendo])

  function elegir(file) {
    setError('')
    if (!file) return setArchivo(null)
    if (!/\.(xlsx|csv)$/i.test(file.name)) {
      setArchivo(null)
      return setError('El archivo debe ser .xlsx o .csv.')
    }
    if (file.size > 2 * 1024 * 1024) {
      setArchivo(null)
      return setError('El archivo supera los 2 MB.')
    }
    setArchivo(file)
  }

  async function bajarPlantilla() {
    setBajandoPlantilla(true)
    setError('')
    try {
      await descargarArchivo(
        `/docente/cursos/${curso.id}/estudiantes/plantilla`,
        sesion.token,
        onSesionExpirada,
        'plantilla_estudiantes.xlsx'
      )
    } catch (err) {
      setError(err.message)
    } finally {
      setBajandoPlantilla(false)
    }
  }

  async function subir() {
    if (!archivo) return setError('Selecciona un archivo primero.')
    const formData = new FormData()
    formData.append('archivo', archivo)
    setSubiendo(true)
    setError('')
    setResultado(null)
    setCredDescargadas(false)
    setCredError('')
    try {
      const response = await fetchConSesion(
        `${API_BASE}/docente/cursos/${curso.id}/estudiantes/carga`,
        { method: 'POST', body: formData },
        sesion.token,
        onSesionExpirada
      )
      if (!response.ok) throw new Error(await mensajeDeError(response, 'No se pudo procesar el archivo.'))
      setResultado(await response.json())
      setArchivo(null)
      if (inputRef.current) inputRef.current.value = ''
      onProcesado?.()
    } catch (err) {
      setError(err.message)
    } finally {
      setSubiendo(false)
    }
  }

  async function bajarCredenciales() {
    setCredBajando(true)
    setCredError('')
    try {
      await descargarArchivo(
        `/docente/cargas-estudiantes/${encodeURIComponent(resultado.credenciales_id)}/credenciales`,
        sesion.token,
        onSesionExpirada,
        'credenciales_estudiantes.xlsx'
      )
      setCredDescargadas(true)
    } catch (err) {
      setCredError(err.message)
    } finally {
      setCredBajando(false)
    }
  }

  function soltar(event) {
    event.preventDefault()
    setArrastrando(false)
    if (!subiendo) elegir(event.dataTransfer.files?.[0] || null)
  }

  return (
    <Card
      title="Carga masiva de estudiantes"
      icon={FileSpreadsheet}
      description="Crea las cuentas y matricula a todo el curso con un solo archivo."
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
                <Th>Obligatoria</Th>
                <Th>Qué va aquí</Th>
                <Th>Ejemplo</Th>
              </THead>
              <TBody>
                {COLUMNAS.map((c) => (
                  <Tr key={c.nombre}>
                    <Td className="font-mono text-xs">{c.nombre}</Td>
                    <Td>{c.requerida ? <Badge tone="clay">Obligatoria</Badge> : <Badge>Opcional</Badge>}</Td>
                    <Td>{c.detalle}</Td>
                    <Td className="font-mono text-xs text-ink-muted">{c.ejemplo}</Td>
                  </Tr>
                ))}
              </TBody>
            </Table>
          </div>
        )}
      </section>

      <div>
        <Button variant="secondary" onClick={bajarPlantilla} disabled={bajandoPlantilla || subiendo}>
          <Download size={15} />
          {bajandoPlantilla ? 'Descargando...' : 'Descargar plantilla'}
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
          id={`archivo-estudiantes-${curso.id}`}
          type="file"
          accept=".xlsx,.csv"
          className="sr-only"
          disabled={subiendo}
          onChange={(event) => elegir(event.target.files?.[0] || null)}
        />
        <label
          htmlFor={subiendo ? undefined : `archivo-estudiantes-${curso.id}`}
          aria-disabled={subiendo || undefined}
          className={`rounded-lg border border-line-strong bg-surface px-3 py-1.5 text-sm font-medium text-ink ${FOCUS_RING} ${
            subiendo ? 'opacity-50 pointer-events-none cursor-not-allowed' : 'cursor-pointer hover:bg-paper'
          }`}
        >
          {archivo ? 'Elegir otro archivo' : 'Elegir archivo'}
        </label>
      </div>

      <div className="flex flex-wrap items-center gap-3">
        <Button size="lg" onClick={subir} disabled={subiendo || !archivo}>
          <Upload size={15} />
          {subiendo ? 'Procesando...' : 'Cargar estudiantes'}
        </Button>
        {subiendo && (
          <Spinner label={`Creando cuentas y matriculando... ${formatoSegundos(segundos)} (puede tardar hasta un minuto)`} />
        )}
      </div>

      {error && <Notice tone="danger">{error}</Notice>}

      {resultado && (
        <section ref={resultadoRef} className="flex flex-col gap-4" aria-label="Resultado de la carga">
          <h4 className="text-base font-semibold text-ink">Resultado de la carga</h4>
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
            <StatTile label="Creados" value={resultado.creados} />
            <StatTile label="Ya existían y se matricularon" value={resultado.matriculados_existentes} />
            <StatTile label="Ya matriculados" value={resultado.ya_matriculados} />
            <StatTile label="Errores" value={resultado.errores?.length || 0} />
          </div>

          {resultado.credenciales_id && (
            <div className="border border-moss-200 bg-moss-50 rounded-lg p-5 flex flex-col gap-3">
              <div className="flex flex-wrap items-center gap-3">
                <Button size="lg" onClick={bajarCredenciales} disabled={credBajando || credDescargadas}>
                  <KeyRound size={15} />
                  {credBajando ? 'Descargando...' : credDescargadas ? 'Credenciales descargadas' : 'Descargar credenciales'}
                </Button>
                {credDescargadas && (
                  <span className="inline-flex items-center gap-1.5 text-sm text-moss-700">
                    <CheckCircle2 size={15} />
                    Descargadas. Ya no se pueden volver a bajar.
                  </span>
                )}
              </div>
              <Notice tone="warning" icon={AlertTriangle}>
                {credencialesPendientes
                  ? 'Aún no descargas las credenciales. Solo se pueden descargar una vez y expiran en 30 minutos; no cierres esta pantalla antes de bajarlas.'
                  : 'Entrega a cada estudiante su usuario y contraseña temporal; deberá cambiarla al ingresar.'}
              </Notice>
              {credError && <Notice tone="danger">{credError}</Notice>}
            </div>
          )}

          {resultado.errores?.length > 0 && (
            <div className="flex flex-col gap-2">
              <h5 className="text-sm font-semibold text-ink">Filas con errores</h5>
              <p className="text-xs text-ink-muted">Corrige estas filas en tu archivo y vuelve a subirlo; las demás ya se procesaron.</p>
              <Table>
                <THead>
                  <Th>Fila</Th>
                  <Th>Cédula</Th>
                  <Th>Motivo</Th>
                </THead>
                <TBody>
                  {resultado.errores.map((e, i) => (
                    <Tr key={i} tone="danger">
                      <Td numeric>{e.fila}</Td>
                      <Td className="font-mono text-xs">{e.cedula || '--'}</Td>
                      <Td>{e.motivo}</Td>
                    </Tr>
                  ))}
                </TBody>
              </Table>
            </div>
          )}
        </section>
      )}
    </Card>
  )
}

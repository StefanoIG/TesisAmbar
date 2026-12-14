import { useRef, useState } from 'react'
import { Upload, Download } from 'lucide-react'
import { API_BASE, descargarArchivo, fetchConSesion, mensajeDeError } from '../api.js'
import StatTile from './StatTile.jsx'
import CursoSelect, { useCursoFiltro } from './CursoSelect.jsx'
import { Button, Card, Notice, Table, THead, Th, TBody, Tr, Td } from './ui'

export default function CargaMasivaTab({ sesion, onSesionExpirada }) {
  const inputRef = useRef(null)
  const [archivo, setArchivo] = useState(null)
  const [subiendo, setSubiendo] = useState(false)
  const [descargando, setDescargando] = useState(false)
  const [resultado, setResultado] = useState(null)
  const [error, setError] = useState('')
  const { cursos, cursoId, setCursoId } = useCursoFiltro(sesion, onSesionExpirada)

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
      if (!response.ok) throw new Error(await mensajeDeError(response))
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
        title="Cargar resultados desde Excel o CSV"
        icon={Upload}
        description="Sube un archivo .xlsx o .csv con resultados de actividades. Columnas: student_id, materia, tema, puntaje y, opcionalmente, nombre, tiempo_respuesta, errores y fecha."
        className="max-w-xl"
      >
        <CursoSelect
          cursos={cursos}
          value={cursoId}
          onChange={setCursoId}
          label="Curso (opcional)"
          help="Si eliges un curso, las filas de estudiantes que no estén matriculados en él se reportan como error."
        />
        <div>
          <Button variant="secondary" size="sm" onClick={bajarPlantilla} disabled={descargando}>
            <Download size={14} />
            {descargando ? 'Descargando...' : 'Descargar plantilla'}
          </Button>
        </div>
        <input
          ref={inputRef}
          type="file"
          accept=".xlsx,.csv"
          aria-label="Archivo de resultados"
          onChange={(event) => setArchivo(event.target.files?.[0] || null)}
          className="text-sm text-ink-muted file:mr-3 file:rounded-lg file:border file:border-line-strong file:bg-surface file:px-3 file:py-1.5 file:text-sm file:font-medium file:text-ink hover:file:bg-paper"
        />
        <Button onClick={cargarArchivo} size="lg" disabled={subiendo || !archivo}>
          {subiendo ? 'Subiendo...' : 'Cargar archivo'}
        </Button>
        {error && <Notice tone="danger">{error}</Notice>}
      </Card>

      {resultado && (
        <section className="flex flex-col gap-4">
          <h2 className="text-base font-semibold text-ink">Resultado de la carga</h2>
          <div className="grid grid-cols-3 gap-3 max-w-xl">
            <StatTile label="Filas" value={resultado.total_filas} />
            <StatTile label="Exitosas" value={resultado.exitosas} />
            <StatTile label="Fallidas" value={resultado.fallidas} />
          </div>
          {resultado.errores && resultado.errores.length > 0 && (
            <Table className="max-w-xl">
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
          )}
        </section>
      )}
    </div>
  )
}

import { useCallback, useEffect, useRef, useState } from 'react'
import { BookOpen } from 'lucide-react'
import { enviarJson, formatearFecha, pedirJson } from '../api.js'
import { DURATION, EASE, useStagger } from '../motion.js'
import Spinner from './Spinner.jsx'
import { Badge, Button, Card, EmptyState, Field, FormFooter, Input, Notice, Table, THead, Th, TBody, Tr, Td } from './ui'

export default function MisCursosTab({ sesion, onSesionExpirada }) {
  const [cursos, setCursos] = useState(null)
  const [error, setError] = useState('')
  const [codigo, setCodigo] = useState('')
  const [enviando, setEnviando] = useState(false)
  const [msg, setMsg] = useState(null)
  const tbodyRef = useRef(null)

  useStagger(
    tbodyRef,
    '[data-curso-row]',
    { y: 8, step: 40, duration: DURATION.fast, ease: EASE.out, enabled: Boolean(cursos?.length) },
    [cursos?.length]
  )

  const cargar = useCallback(async () => {
    try {
      setCursos(await pedirJson('/estudiante/cursos', sesion, onSesionExpirada, 'No se pudieron cargar tus cursos.'))
      setError('')
    } catch (err) {
      setError(err.message)
    }
  }, [sesion, onSesionExpirada])

  useEffect(() => {
    cargar()
  }, [cargar])

  async function unirse(event) {
    event.preventDefault()
    const limpio = codigo.trim().toUpperCase()
    if (!limpio) {
      setMsg({ texto: 'Ingresa el código de tu curso.', ok: false })
      return
    }
    setEnviando(true)
    setMsg(null)
    try {
      const data = await enviarJson('POST', '/estudiante/cursos/unirse', { codigo: limpio }, sesion, onSesionExpirada, 'No se pudo unir al curso.')
      setMsg({
        texto: data?.ya_matriculado
          ? `Ya estabas matriculado en ${data.curso.nombre}.`
          : `Te uniste a ${data?.curso?.nombre || 'el curso'}.`,
        ok: true,
      })
      setCodigo('')
      cargar()
    } catch (err) {
      setMsg({ texto: err.message, ok: false })
    } finally {
      setEnviando(false)
    }
  }

  return (
    <div className="flex flex-col gap-8">
      <Card
        className="max-w-xl"
        title="Unirme con código"
        description="Tu docente te entrega un código de 6 caracteres para matricularte en su curso."
      >
        <form onSubmit={unirse} className="flex flex-col gap-4">
          <Field label="Código del curso">
            <Input
              type="text"
              autoComplete="off"
              autoCapitalize="characters"
              maxLength={6}
              placeholder="Ej. ABC123"
              value={codigo}
              onChange={(event) => setCodigo(event.target.value.toUpperCase())}
              className="font-display tracking-widest"
            />
          </Field>
          {msg && <Notice tone={msg.ok ? 'success' : 'danger'}>{msg.texto}</Notice>}
          <FormFooter>
            <Button type="submit" disabled={enviando || !codigo.trim()}>
              {enviando ? 'Uniendo...' : 'Unirme al curso'}
            </Button>
          </FormFooter>
        </form>
      </Card>

      <Card title="Mis cursos" icon={BookOpen}>
        {error && <Notice tone="danger">{error}</Notice>}
        {!cursos && !error && <Spinner label="Cargando cursos..." />}
        {cursos && cursos.length === 0 && (
          <EmptyState title="Todavía no estás en ningún curso">
            Ingresa arriba el código que te dio tu docente.
          </EmptyState>
        )}
        {cursos && cursos.length > 0 && (
          <Table>
            <THead>
              <Th>Curso</Th>
              <Th>Paralelo</Th>
              <Th>Período</Th>
              <Th>Docente</Th>
              <Th>Matrícula</Th>
              <Th>Estado</Th>
            </THead>
            <TBody ref={tbodyRef}>
              {cursos.map((c) => (
                <Tr key={c.id} data-curso-row="">
                  <Td className="font-medium">{c.nombre}</Td>
                  <Td>{c.paralelo || '--'}</Td>
                  <Td>{c.periodo || '--'}</Td>
                  <Td>{c.docente || '--'}</Td>
                  <Td numeric>{formatearFecha(c.fecha_matricula)}</Td>
                  <Td>
                    <Badge tone={c.activo ? 'moss' : 'neutral'}>{c.activo ? 'Activo' : 'Archivado'}</Badge>
                  </Td>
                </Tr>
              ))}
            </TBody>
          </Table>
        )}
      </Card>
    </div>
  )
}

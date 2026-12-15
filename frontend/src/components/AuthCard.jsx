import { useRef, useState } from 'react'
import { autenticar } from '../api.js'
import { DURATION, EASE, shakeElement, useStagger } from '../motion.js'
import SubNav from './SubNav.jsx'
import { Button, Field, Input, Notice, PasswordInput } from './ui'

const MODOS = [
  { id: 'login', label: 'Iniciar sesión' },
  { id: 'registro', label: 'Crear cuenta de estudiante' },
]

const USUARIO_RE = /^[a-z0-9._-]{3,30}$/i

// Validación en cliente (espejo de las reglas del backend). Devuelve { campo: mensaje }.
function validar(modo, v) {
  const errores = {}
  if (modo === 'login') {
    if (!v.usuario.trim()) errores.usuario = 'Ingresa tu usuario.'
    if (!v.password) errores.password = 'Ingresa tu contraseña.'
    return errores
  }
  if (!v.nombre.trim()) errores.nombre = 'Ingresa tu nombre.'
  if (!USUARIO_RE.test(v.usuario.trim())) {
    errores.usuario = 'Usa de 3 a 30 caracteres: letras, números, punto, guion o guion bajo.'
  }
  if (v.password.length < 6) errores.password = 'La contraseña debe tener al menos 6 caracteres.'
  if (v.confirmar !== v.password) errores.confirmar = 'Las contraseñas no coinciden.'
  return errores
}

// Tarjeta de acceso: iniciar sesión o crear cuenta de estudiante. Llama onSesion(sesion) al tener éxito.
export default function AuthCard({ onSesion, className = '' }) {
  const [modo, setModo] = useState('login')
  const [valores, setValores] = useState({ nombre: '', usuario: '', password: '', confirmar: '', codigoCurso: '' })
  const [tocados, setTocados] = useState({})
  const [error, setError] = useState('')
  const [enviando, setEnviando] = useState(false)
  const cardRef = useRef(null)
  const formRef = useRef(null)

  const errores = validar(modo, valores)
  const mostrar = (campo) => (tocados[campo] ? errores[campo] : undefined)
  const esRegistro = modo === 'registro'

  useStagger(
    formRef,
    '[data-register-field]',
    { y: 8, step: 45, duration: DURATION.fast, ease: EASE.out, enabled: esRegistro },
    [esRegistro]
  )

  function cambiar(campo) {
    return (event) => setValores((prev) => ({ ...prev, [campo]: event.target.value }))
  }
  function tocar(campo) {
    return () => setTocados((prev) => ({ ...prev, [campo]: true }))
  }

  function cambiarModo(nuevo) {
    setModo(nuevo)
    setError('')
    setTocados({})
  }

  async function enviar(event) {
    event.preventDefault()
    setError('')
    if (Object.keys(errores).length > 0) {
      setTocados({ nombre: true, usuario: true, password: true, confirmar: true })
      shakeElement(cardRef.current, { distance: 5 })
      return
    }
    setEnviando(true)
    try {
      const sesion = await autenticar(modo, {
        nombre: valores.nombre.trim(),
        usuario: valores.usuario.trim(),
        password: valores.password,
        codigoCurso: valores.codigoCurso.trim().toUpperCase(),
      })
      setValores({ nombre: '', usuario: '', password: '', confirmar: '', codigoCurso: '' })
      onSesion(sesion)
    } catch (err) {
      setError(err.message)
      shakeElement(cardRef.current, { distance: 5 })
    } finally {
      setEnviando(false)
    }
  }

  return (
    <div ref={cardRef} className={`bg-surface border border-line rounded-lg p-6 flex flex-col gap-5 ${className}`}>
      <SubNav secciones={MODOS} activa={modo} onChange={cambiarModo} />

      <form ref={formRef} onSubmit={enviar} noValidate className="flex flex-col gap-4">
        {esRegistro && (
          <div data-register-field="">
            <Field label="Nombre" error={mostrar('nombre')}>
              <Input
                type="text"
                autoComplete="name"
                value={valores.nombre}
                onChange={cambiar('nombre')}
                onBlur={tocar('nombre')}
              />
            </Field>
          </div>
        )}
        <Field
          label="Usuario"
          error={mostrar('usuario')}
          help={esRegistro ? 'De 3 a 30 caracteres: letras, números, punto, guion o guion bajo.' : undefined}
        >
          <Input
            type="text"
            autoComplete="username"
            autoCapitalize="none"
            value={valores.usuario}
            onChange={cambiar('usuario')}
            onBlur={tocar('usuario')}
          />
        </Field>
        <Field label="Contraseña" error={mostrar('password')} help={esRegistro ? 'Mínimo 6 caracteres.' : undefined}>
          <PasswordInput
            autoComplete={esRegistro ? 'new-password' : 'current-password'}
            value={valores.password}
            onChange={cambiar('password')}
            onBlur={tocar('password')}
          />
        </Field>
        {esRegistro && (
          <div data-register-field="">
            <Field label="Confirmar contraseña" error={mostrar('confirmar')}>
              <PasswordInput
                autoComplete="new-password"
                value={valores.confirmar}
                onChange={cambiar('confirmar')}
                onBlur={tocar('confirmar')}
              />
            </Field>
          </div>
        )}
        {esRegistro && (
          <div data-register-field="">
            <Field label="Código de curso (opcional)" help="Si tu docente te dio un código, te matriculamos al crear la cuenta.">
              <Input
                type="text"
                autoComplete="off"
                autoCapitalize="characters"
                maxLength={6}
                placeholder="Ej. ABC123"
                value={valores.codigoCurso}
                onChange={cambiar('codigoCurso')}
                className="font-display tracking-widest uppercase"
              />
            </Field>
          </div>
        )}
        {error && <Notice tone="danger">{error}</Notice>}
        <Button type="submit" size="lg" full disabled={enviando}>
          {enviando ? 'Enviando...' : esRegistro ? 'Crear cuenta' : 'Iniciar sesión'}
        </Button>
      </form>

      <p className="text-xs text-ink-muted">
        {esRegistro
          ? 'Las cuentas de docente las crea el administrador.'
          : 'Si eres docente, usa la cuenta que te entregó el administrador.'}
      </p>
    </div>
  )
}

import { useState } from 'react'
import { API_BASE } from '../api.js'
import { Button, Field, Input, Notice } from './ui'

export default function Login({ onLogin }) {
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')

  async function hacerLogin(event) {
    event.preventDefault()
    setError('')
    if (!username.trim() || !password) {
      setError('Ingresa usuario y contraseña.')
      return
    }

    try {
      const response = await fetch(`${API_BASE}/auth/login`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ username: username.trim(), password }),
      })

      if (!response.ok) {
        throw new Error(
          response.status === 401 ? 'Usuario o contraseña incorrectos.' : `Error: ${response.status}`
        )
      }

      const data = await response.json()
      setPassword('')
      onLogin(data)
    } catch (err) {
      setError(err.message)
    }
  }

  return (
    <div className="flex justify-center md:pt-10">
      <div className="w-full max-w-sm bg-surface border border-line rounded-lg p-8 flex flex-col gap-6">
        <div>
          <p className="text-xs font-medium text-ink-muted uppercase tracking-wide">Prototipo de tesis · ULEAM</p>
          <h1 className="font-display text-2xl font-medium text-ink tracking-tight mt-2">Agente Educativo</h1>
          <p className="text-sm text-ink-muted mt-2">
            Acceso para docentes y administradores. El chat y el registro de intentos del estudiante no
            requieren cuenta.
          </p>
        </div>

        <form onSubmit={hacerLogin} className="flex flex-col gap-4">
          <Field label="Usuario">
            <Input
              id="loginUsername"
              type="text"
              autoComplete="username"
              value={username}
              onChange={(event) => setUsername(event.target.value)}
            />
          </Field>
          <Field label="Contraseña">
            <Input
              id="loginPassword"
              type="password"
              autoComplete="current-password"
              value={password}
              onChange={(event) => setPassword(event.target.value)}
            />
          </Field>
          <Button type="submit" size="lg" full>
            Iniciar sesión
          </Button>
          {error && <Notice tone="danger">{error}</Notice>}
        </form>
      </div>
    </div>
  )
}

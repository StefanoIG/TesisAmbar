import { useState } from 'react'
import { Lock } from 'lucide-react'
import { API_BASE } from '../api.js'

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
    <div className="bg-white rounded-2xl shadow-sm border border-slate-200 max-w-md w-full p-6">
      <div className="flex items-center gap-2 mb-4">
        <Lock className="text-brand-700" size={20} />
        <h3 className="text-lg font-semibold text-slate-800">Iniciar sesión (docente / admin)</h3>
      </div>
      <form onSubmit={hacerLogin} className="flex flex-col gap-4">
        <div className="flex flex-col gap-1.5">
          <label htmlFor="loginUsername" className="text-sm font-semibold text-slate-700">
            Usuario
          </label>
          <input
            id="loginUsername"
            type="text"
            autoComplete="username"
            value={username}
            onChange={(event) => setUsername(event.target.value)}
            className="border-2 border-slate-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-brand-500"
          />
        </div>
        <div className="flex flex-col gap-1.5">
          <label htmlFor="loginPassword" className="text-sm font-semibold text-slate-700">
            Contraseña
          </label>
          <input
            id="loginPassword"
            type="password"
            autoComplete="current-password"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            className="border-2 border-slate-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-brand-500"
          />
        </div>
        <button
          type="submit"
          className="bg-brand-700 hover:bg-brand-800 text-white rounded-lg py-2.5 font-semibold text-sm transition-colors"
        >
          Iniciar sesión
        </button>
        {error && <p className="text-red-600 text-sm">{error}</p>}
      </form>
    </div>
  )
}

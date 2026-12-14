import { Component } from 'react'
import { AlertTriangle, RotateCw } from 'lucide-react'
import { Button } from './ui'

export default class ErrorBoundary extends Component {
  constructor(props) {
    super(props)
    this.state = { hasError: false }
  }

  static getDerivedStateFromError() {
    return { hasError: true }
  }

  componentDidCatch(error, info) {
    console.error('Error inesperado en la interfaz:', error, info)
  }

  render() {
    if (this.state.hasError) {
      return (
        <div className="min-h-screen bg-paper text-ink flex items-center justify-center px-5 py-10">
          <div className="bg-surface border border-line rounded-lg p-8 max-w-md w-full text-center flex flex-col items-center gap-4">
            <div className="w-11 h-11 rounded-full bg-danger-50 border border-danger/30 text-danger flex items-center justify-center">
              <AlertTriangle size={20} />
            </div>
            <div>
              <h1 className="font-display text-2xl font-medium tracking-tight">Algo salió mal</h1>
              <p className="text-sm text-ink-muted mt-2">
                Ocurrió un error inesperado al mostrar esta pantalla. Puedes recargar la página para continuar.
              </p>
            </div>
            <div className="flex flex-wrap justify-center gap-2.5 mt-1">
              <Button onClick={() => window.location.reload()}>
                <RotateCw size={15} />
                Recargar página
              </Button>
              <Button variant="secondary" onClick={() => window.location.assign('/')}>
                Ir al inicio
              </Button>
            </div>
          </div>
        </div>
      )
    }
    return this.props.children
  }
}

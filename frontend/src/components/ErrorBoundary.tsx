import { Component, type ReactNode } from 'react'

interface State {
  error: Error | null
}

// Shows a recovery message instead of a blank page if a component crashes.
export class ErrorBoundary extends Component<{ children: ReactNode }, State> {
  state: State = { error: null }

  static getDerivedStateFromError(error: Error): State {
    return { error }
  }

  componentDidCatch(error: Error) {
    console.error('DocShield SA UI error:', error)
  }

  render() {
    if (!this.state.error) return this.props.children
    return (
      <div className="container-page py-24 text-center">
        <h1 className="text-2xl font-semibold">Something went wrong</h1>
        <p className="mt-2 text-ink-soft">The page hit an unexpected error. Your documents were not stored.</p>
        <button className="btn-primary mt-6" onClick={() => window.location.assign('/')}>
          Reload DocShield SA
        </button>
      </div>
    )
  }
}

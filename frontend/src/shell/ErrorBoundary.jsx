import { Component } from 'react'

/**
 * Catches an unexpected render error so the app shows a recovery screen
 * instead of a blank page. The state is not cleared automatically: a reload
 * is the first safe step because the broken render may repeat.
 */
export default class ErrorBoundary extends Component {
  constructor(props) {
    super(props)
    this.state = { error: null }
  }

  static getDerivedStateFromError(error) {
    return { error }
  }

  componentDidCatch(error, info) {
    console.error('UniSpace could not render this screen.', error, info)
  }

  render() {
    if (!this.state.error) return this.props.children

    return (
      <main className="login-page">
        <section className="login-card" role="alert">
          <p className="eyebrow">UniSpace</p>
          <h1>This screen stopped working</h1>
          <p className="login-intro">
            Your data is safe. Reload the page to continue. If it happens again, tell your
            institution administrator what you were doing.
          </p>
          <button className="btn btn-primary w-100" onClick={() => window.location.reload()} type="button">
            Reload UniSpace
          </button>
        </section>
      </main>
    )
  }
}

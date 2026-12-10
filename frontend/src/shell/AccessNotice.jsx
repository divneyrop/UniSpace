// One denied-access screen for every workspace, so a role that lacks a
// capability always reads the same way. The backend still refuses the request:
// this screen is guidance, not a security boundary.
export default function AccessNotice({ eyebrow = 'Not available', message, title }) {
  return (
    <section className="access-notice" aria-labelledby="access-notice-title">
      <p className="eyebrow">{eyebrow}</p>
      <h1 id="access-notice-title">{title}</h1>
      <p className="alert alert-warning" role="alert">{message}</p>
      <a className="btn btn-outline-secondary btn-sm" href="#/overview">
        Go to my overview
      </a>
    </section>
  )
}

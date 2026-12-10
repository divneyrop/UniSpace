// Shared visual building blocks for the role overviews. Data helpers live in
// overviewUtils.js so this file only exports components.
export function Skeleton({ lines = 2 }) {
  return (
    <div aria-hidden="true" className="overview-skeleton">
      {Array.from({ length: lines }, (_, index) => (
        <span className="overview-skeleton-bar" key={index} />
      ))}
    </div>
  )
}

export function WidgetError({ message, onRetry }) {
  return (
    <div className="overview-error" role="alert">
      <p>{message}</p>
      <button className="btn btn-outline-secondary btn-sm" onClick={onRetry} type="button">
        Retry
      </button>
    </div>
  )
}

export function KpiCard({ error, hint, label, loading, onClick, onRetry, value }) {
  if (error) {
    return (
      <div className="overview-kpi">
        <span className="overview-kpi-label">{label}</span>
        <span className="overview-kpi-hint">{error}</span>
        <button className="btn btn-link btn-sm overview-kpi-retry" onClick={onRetry} type="button">
          Retry
        </button>
      </div>
    )
  }

  const content = (
    <>
      <span className="overview-kpi-label">{label}</span>
      {loading ? (
        <span aria-hidden="true" className="overview-kpi-skeleton" />
      ) : (
        <strong className="overview-kpi-value">{value ?? '—'}</strong>
      )}
      <span className="overview-kpi-hint">{hint}</span>
    </>
  )

  if (onClick) {
    return (
      <button className="overview-kpi is-action" onClick={onClick} type="button">
        {content}
        <span aria-hidden="true" className="overview-kpi-arrow">→</span>
      </button>
    )
  }

  return <div className="overview-kpi">{content}</div>
}

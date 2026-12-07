const roleLabels = {
  institution_admin: 'Institution admin',
  campus_manager: 'Campus manager',
  lecturer: 'Lecturer',
  student: 'Student',
}

export default function InstitutionLanding({ accountName, memberships, error, openingId, onSelect, onLogout, isLoggingOut }) {
  return (
    <main className="institution-landing">
      <header className="institution-landing-header">
        <a className="brand" href="#overview" aria-label="UniSpace home">
          <span className="brand-mark" aria-hidden="true">U</span><span>UniSpace</span>
        </a>
        <button className="btn btn-outline-secondary btn-sm" disabled={isLoggingOut} onClick={onLogout} type="button">
          {isLoggingOut ? 'Signing out…' : 'Sign out'}
        </button>
      </header>
      <section className="institution-landing-content" aria-labelledby="institution-landing-title">
        <p className="wayfinding-kicker">Your campus, in view</p>
        <h1 id="institution-landing-title">Where are you working today, {accountName}?</h1>
        <p>Choose an institution to open its resources, bookings, and campus tools.</p>
        {error && <p className="notice error-notice" role="alert">{error}</p>}
        <div className="institution-choice-list">
          {memberships.map((membership) => {
            const id = membership.institution.id
            const opening = openingId === id
            return (
              <article className="institution-choice" key={id}>
                <div className="institution-choice-mark" aria-hidden="true">{membership.institution.name.charAt(0).toUpperCase()}</div>
                <div className="institution-choice-copy">
                  <h2>{membership.institution.name}</h2>
                  <p>{roleLabels[membership.role] ?? membership.role}</p>
                </div>
                <button className="welcome-action" disabled={Boolean(openingId)} onClick={() => onSelect(id)} type="button">
                  {opening ? 'Opening…' : 'Open workspace'} <span aria-hidden="true">→</span>
                </button>
              </article>
            )
          })}
        </div>
      </section>
    </main>
  )
}

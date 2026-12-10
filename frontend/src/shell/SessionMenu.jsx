import { useEffect, useRef, useState } from 'react'

export default function SessionMenu({
  isSigningOut = false,
  onSignOut,
  roleLabel,
  userEmail,
  userName,
}) {
  const [isOpen, setIsOpen] = useState(false)
  const containerRef = useRef(null)
  const triggerRef = useRef(null)
  const initial = (userName || userEmail || '?').charAt(0).toUpperCase()

  useEffect(() => {
    if (!isOpen) return undefined

    function closeOnOutsideClick(event) {
      if (!containerRef.current?.contains(event.target)) setIsOpen(false)
    }

    function closeOnEscape(event) {
      if (event.key === 'Escape') {
        setIsOpen(false)
        triggerRef.current?.focus()
      }
    }

    document.addEventListener('mousedown', closeOnOutsideClick)
    document.addEventListener('keydown', closeOnEscape)
    return () => {
      document.removeEventListener('mousedown', closeOnOutsideClick)
      document.removeEventListener('keydown', closeOnEscape)
    }
  }, [isOpen])

  return (
    <div className="session-menu" ref={containerRef}>
      <button
        aria-expanded={isOpen}
        aria-haspopup="menu"
        aria-label={`Account menu for ${userName || userEmail}`}
        className="session-trigger"
        onClick={() => setIsOpen((open) => !open)}
        ref={triggerRef}
        type="button"
      >
        <span aria-hidden="true" className="account-avatar">{initial}</span>
        <span className="session-copy">
          <strong>{userName}</strong>
          <small>{roleLabel}</small>
        </span>
        <span aria-hidden="true" className={`session-chevron${isOpen ? ' is-open' : ''}`} />
      </button>

      {isOpen && (
        <div className="session-popover" role="menu">
          <div className="session-popover-identity">
            <strong>{userName}</strong>
            <span>{userEmail}</span>
            <span className="session-popover-role">{roleLabel}</span>
          </div>
          <button
            className="btn btn-outline-secondary btn-sm session-sign-out"
            disabled={isSigningOut}
            onClick={onSignOut}
            role="menuitem"
            type="button"
          >
            {isSigningOut ? 'Signing out…' : 'Sign out'}
          </button>
        </div>
      )}
    </div>
  )
}

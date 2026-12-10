export default function NotificationBell({ count = 0, isActive = false, onOpen }) {
  const label = count > 0
    ? `Notifications, ${count} unread`
    : 'Notifications, none unread'

  return (
    <button
      aria-label={label}
      aria-current={isActive ? 'page' : undefined}
      className={`bell-button${isActive ? ' is-active' : ''}`}
      onClick={onOpen}
      type="button"
    >
      <svg aria-hidden="true" className="bell-icon" fill="none" viewBox="0 0 24 24">
        <path
          d="M12 4a5 5 0 0 0-5 5v3.1L5.6 15h12.8L17 12.1V9a5 5 0 0 0-5-5Z"
          stroke="currentColor"
          strokeLinejoin="round"
          strokeWidth="1.6"
        />
        <path d="M10.2 18a1.9 1.9 0 0 0 3.6 0" stroke="currentColor" strokeLinecap="round" strokeWidth="1.6" />
      </svg>
      {count > 0 && (
        <span aria-hidden="true" className="bell-count">
          {count > 99 ? '99+' : count}
        </span>
      )}
    </button>
  )
}

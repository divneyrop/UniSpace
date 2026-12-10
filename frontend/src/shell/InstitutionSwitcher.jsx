import { useEffect, useRef, useState } from 'react'

export default function InstitutionSwitcher({ busy = false, institutions, onChange, value }) {
  const [isOpen, setIsOpen] = useState(false)
  const [activeIndex, setActiveIndex] = useState(0)
  const containerRef = useRef(null)
  const triggerRef = useRef(null)
  const optionRefs = useRef([])

  const selectedIndex = institutions.findIndex((item) => item.id === value)
  const current = institutions[selectedIndex >= 0 ? selectedIndex : 0]

  useEffect(() => {
    if (!isOpen) return
    optionRefs.current[activeIndex]?.focus()
  }, [isOpen, activeIndex])

  useEffect(() => {
    if (!isOpen) return undefined

    function closeOnOutsideClick(event) {
      if (!containerRef.current?.contains(event.target)) setIsOpen(false)
    }

    document.addEventListener('mousedown', closeOnOutsideClick)
    return () => document.removeEventListener('mousedown', closeOnOutsideClick)
  }, [isOpen])

  function openMenu() {
    if (busy) return
    setActiveIndex(selectedIndex >= 0 ? selectedIndex : 0)
    setIsOpen(true)
  }

  function closeMenu() {
    setIsOpen(false)
    triggerRef.current?.focus()
  }

  function choose(institutionId) {
    setIsOpen(false)
    triggerRef.current?.focus()
    if (institutionId !== value) onChange(institutionId)
  }

  function focusOption(index) {
    setActiveIndex(index)
    optionRefs.current[index]?.focus()
  }

  function handleTriggerKeyDown(event) {
    if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
      event.preventDefault()
      openMenu()
    }
  }

  function handleMenuKeyDown(event) {
    if (!institutions.length) return

    if (event.key === 'Escape') {
      event.preventDefault()
      closeMenu()
      return
    }
    if (event.key === 'Tab') {
      setIsOpen(false)
      return
    }
    if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
      event.preventDefault()
      const step = event.key === 'ArrowDown' ? 1 : -1
      focusOption((activeIndex + step + institutions.length) % institutions.length)
      return
    }
    if (event.key === 'Home' || event.key === 'End') {
      event.preventDefault()
      focusOption(event.key === 'Home' ? 0 : institutions.length - 1)
      return
    }
    if (event.key === 'Enter' || event.key === ' ') {
      event.preventDefault()
      choose(institutions[activeIndex].id)
    }
  }

  if (!current) return null

  return (
    <div className="institution-switcher" ref={containerRef}>
      <button
        aria-expanded={isOpen}
        aria-haspopup="listbox"
        aria-label={`Active institution: ${current.name}. Change institution`}
        className="institution-switcher-trigger"
        disabled={busy}
        onClick={() => (isOpen ? closeMenu() : openMenu())}
        onKeyDown={handleTriggerKeyDown}
        ref={triggerRef}
        type="button"
      >
        <span aria-hidden="true" className="institution-switcher-dot" />
        <span className="institution-switcher-copy">
          <span className="institution-switcher-caption">Active institution</span>
          <span className="institution-switcher-name">{busy ? 'Switching…' : current.name}</span>
        </span>
        <span
          aria-hidden="true"
          className={`institution-switcher-chevron${isOpen ? ' is-open' : ''}`}
        />
      </button>

      {isOpen && (
        <ul
          aria-label="Choose an institution"
          className="institution-switcher-menu"
          onKeyDown={handleMenuKeyDown}
          role="listbox"
        >
          {institutions.map((institution, index) => {
            const isSelected = institution.id === value
            return (
              <li key={institution.id} role="none">
                <button
                  aria-selected={isSelected}
                  className={`institution-switcher-option${isSelected ? ' is-selected' : ''}`}
                  onClick={() => choose(institution.id)}
                  onFocus={() => setActiveIndex(index)}
                  ref={(element) => { optionRefs.current[index] = element }}
                  role="option"
                  tabIndex={-1}
                  type="button"
                >
                  <span className="institution-switcher-option-name">{institution.name}</span>
                  {isSelected && <span aria-hidden="true" className="institution-switcher-check">✓</span>}
                </button>
              </li>
            )
          })}
        </ul>
      )}
    </div>
  )
}

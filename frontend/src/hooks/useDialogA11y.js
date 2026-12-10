import { useEffect, useRef } from 'react'

const focusableSelector = [
  'a[href]',
  'button:not([disabled])',
  'input:not([disabled]):not([type="hidden"])',
  'select:not([disabled])',
  'textarea:not([disabled])',
  '[tabindex]:not([tabindex="-1"])',
].join(',')

function visibleFocusable(container) {
  if (!container) return []
  return [...container.querySelectorAll(focusableSelector)]
    .filter((element) => element.getClientRects().length > 0)
}

/**
 * Gives a modal or drawer the expected keyboard behaviour: focus moves inside
 * when it opens, Tab stays inside, Escape closes it, and focus returns to the
 * control that opened it. The callback is kept in a ref so an inline onClose
 * does not re-run the effect on every render.
 */
export function useDialogA11y(onClose, { active = true } = {}) {
  const containerRef = useRef(null)
  const onCloseRef = useRef(onClose)
  const restoreRef = useRef(null)

  useEffect(() => {
    onCloseRef.current = onClose
  }, [onClose])

  useEffect(() => {
    if (!active) return undefined
    const container = containerRef.current
    restoreRef.current = document.activeElement
    const items = visibleFocusable(container)
    if (items.length) items[0].focus()
    else container?.focus?.()

    function handleKeyDown(event) {
      if (event.key === 'Escape') {
        event.stopPropagation()
        onCloseRef.current?.()
        return
      }
      if (event.key !== 'Tab') return
      const focusable = visibleFocusable(containerRef.current)
      if (focusable.length === 0) return
      const first = focusable[0]
      const last = focusable[focusable.length - 1]
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault()
        last.focus()
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault()
        first.focus()
      }
    }

    document.addEventListener('keydown', handleKeyDown)
    return () => {
      document.removeEventListener('keydown', handleKeyDown)
      restoreRef.current?.focus?.()
    }
  }, [active])

  return containerRef
}

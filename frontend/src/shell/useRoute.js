import { useEffect, useState } from 'react'
import { readRoute, subscribeToRoute } from './routeState.js'

export function useRoute() {
  const [route, setRoute] = useState(() => (
    typeof window === 'undefined' ? { params: {}, view: '' } : readRoute(window.location.hash)
  ))

  useEffect(() => subscribeToRoute(setRoute), [])

  return route
}

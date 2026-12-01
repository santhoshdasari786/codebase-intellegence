import { useSyncExternalStore } from 'react'

/** Whether a CSS media query matches; true where the browser cannot say. */
export function useMediaQuery(query: string): boolean {
  const matcher = () =>
    typeof window.matchMedia === 'function' ? window.matchMedia(query) : undefined
  return useSyncExternalStore(
    (changed) => {
      const list = matcher()
      list?.addEventListener('change', changed)
      return () => list?.removeEventListener('change', changed)
    },
    () => matcher()?.matches ?? true,
  )
}

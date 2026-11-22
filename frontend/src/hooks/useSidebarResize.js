import { useRef, useState } from 'react'

// Mobile: an overlay drawer, most of the screen. Desktop: wide enough that
// contest problem titles aren't cut down to a letter or two.
const defaultWidth = () =>
  typeof window !== 'undefined' && window.innerWidth < 768
    ? Math.min(300, Math.round(window.innerWidth * 0.85))
    : 256

/** Drag-to-resize sidebar width, clamped to [min, max] px. */
export function useSidebarResize(initial = defaultWidth(), min = 200, max = 400) {
  const [width, setWidth] = useState(initial)
  const resizing = useRef(false)

  const startResize = () => {
    resizing.current = true
    document.body.style.cursor = 'col-resize'
    document.body.style.userSelect = 'none'

    const onMove = (e) => {
      if (!resizing.current) return
      setWidth(Math.min(max, Math.max(min, e.clientX)))
    }
    const onUp = () => {
      resizing.current = false
      document.body.style.cursor = ''
      document.body.style.userSelect = ''
      window.removeEventListener('mousemove', onMove)
      window.removeEventListener('mouseup', onUp)
    }
    window.addEventListener('mousemove', onMove)
    window.addEventListener('mouseup', onUp)
  }

  return { width, startResize }
}

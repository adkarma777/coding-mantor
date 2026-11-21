import { useRef, useState } from 'react'

/** Drag-to-resize sidebar width, clamped to [min, max] px. */
export function useSidebarResize(initial = 208, min = 160, max = 400) {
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

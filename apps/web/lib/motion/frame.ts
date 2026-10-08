/** Runs a frame loop only while the element is on screen and the tab is visible. */
export function watchFrame(
  el: Element,
  reduce: boolean,
  draw: (time: number) => void,
) {
  let frame = 0
  let onScreen = false
  const rect = el.getBoundingClientRect()
  onScreen = rect.bottom > 0 && rect.top < window.innerHeight

  const loop = (time: number) => {
    draw(time)
    frame = requestAnimationFrame(loop)
  }

  const stop = () => cancelAnimationFrame(frame)

  const start = () => {
    stop()
    if (!reduce && onScreen && !document.hidden) {
      frame = requestAnimationFrame(loop)
    }
  }

  const observer = new IntersectionObserver(([entry]) => {
    onScreen = Boolean(entry?.isIntersecting)
    if (onScreen) start()
    else stop()
  })
  observer.observe(el)

  const onVisibility = () => {
    if (document.hidden) stop()
    else start()
  }
  document.addEventListener("visibilitychange", onVisibility)
  start()

  return () => {
    stop()
    observer.disconnect()
    document.removeEventListener("visibilitychange", onVisibility)
  }
}

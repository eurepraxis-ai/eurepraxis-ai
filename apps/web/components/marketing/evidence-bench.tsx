"use client"

import { useEffect, useRef } from "react"
import { BENCH_COMPLETE_AT, renderBench, worldSize } from "@/components/marketing/evidence-scene"
import { watchFrame } from "@/lib/motion/frame"

export function EvidenceBench() {
  const canvasRef = useRef<HTMLCanvasElement>(null)
  const monoRef = useRef<HTMLSpanElement>(null)

  useEffect(() => {
    const canvas = canvasRef.current
    const mono = monoRef.current
    if (!canvas || !mono) return
    const context = canvas.getContext("2d")
    if (!context) return

    const media = window.matchMedia("(prefers-reduced-motion: reduce)")
    let elapsed = 0
    let last = -1
    let bitmap = ""

    const paint = (seconds: number, reduced: boolean) => {
      const cssWidth = canvas.clientWidth
      if (cssWidth < 2) return
      const spec = worldSize(cssWidth)
      const dpr = Math.min(window.devicePixelRatio || 1, 2)
      const cssHeight = Math.max(1, Math.round(cssWidth * (spec.h / spec.w)))
      canvas.style.aspectRatio = `${spec.w} / ${spec.h}`
      canvas.style.height = `${cssHeight}px`
      const key = `${spec.mode}:${cssWidth}:${cssHeight}:${dpr}`
      if (key !== bitmap) {
        bitmap = key
        canvas.width = Math.round(cssWidth * dpr)
        canvas.height = Math.round(cssHeight * dpr)
      }
      const phase = renderBench(context, cssWidth, cssHeight, dpr, seconds, reduced, {
        sans: getComputedStyle(canvas).fontFamily,
        mono: getComputedStyle(mono).fontFamily,
      })
      canvas.dataset.phase = phase
    }

    const reduced = () => media.matches
    paint(reduced() ? BENCH_COMPLETE_AT : 0, reduced())

    const stop = watchFrame(canvas, reduced(), (now) => {
      if (reduced()) {
        paint(BENCH_COMPLETE_AT, true)
        return
      }
      if (last < 0) last = now
      elapsed += Math.min(0.1, (now - last) / 1000)
      last = now
      paint(elapsed, false)
    })

    const observer = new ResizeObserver(() => {
      bitmap = ""
      paint(reduced() ? BENCH_COMPLETE_AT : elapsed, reduced())
    })
    observer.observe(canvas.parentElement ?? canvas)

    return () => {
      stop()
      observer.disconnect()
    }
  }, [])

  return (
    <div className="relative">
      <span ref={monoRef} className="pointer-events-none absolute size-0 overflow-hidden font-mono" aria-hidden>
        mono
      </span>
      <canvas
        ref={canvasRef}
        data-phase="query"
        aria-hidden
        className="pointer-events-none block aspect-[390/980] w-full bg-band font-sans min-[640px]:aspect-[1120/620]"
      />
    </div>
  )
}

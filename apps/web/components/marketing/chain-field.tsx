"use client"

import { useEffect, useRef } from "react"
import type { BufferGeometry, PointsMaterial, WebGLRenderer } from "three"
import { watchFrame } from "@/lib/motion/frame"

function unit(seed: number) {
  let value = seed >>> 0
  return () => {
    value = (value + 0x6d2b79f5) | 0
    let t = Math.imul(value ^ (value >>> 15), 1 | value)
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296
  }
}

export function ChainField() {
  const host = useRef<HTMLDivElement>(null)

  useEffect(() => {
    const el = host.current
    if (!el) return
    const state = { disposed: false }
    let stopFrame = () => {}
    let observer: ResizeObserver | null = null
    let renderer: WebGLRenderer | null = null
    let geometry: BufferGeometry | null = null
    let material: PointsMaterial | null = null

    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches

    import("three")
      .then((THREE) => {
        if (state.disposed) return
        const webgl = new THREE.WebGLRenderer({
          antialias: false,
          alpha: true,
          powerPreference: "low-power",
        })
        if (!webgl.getContext()) {
          webgl.dispose()
          return
        }
        renderer = webgl
        webgl.setPixelRatio(Math.min(window.devicePixelRatio, 1.5))
        webgl.setClearColor(0x000000, 0)
        webgl.domElement.className = "block size-full"
        el.replaceChildren(webgl.domElement)

        const scene = new THREE.Scene()
        const camera = new THREE.PerspectiveCamera(48, 1, 0.1, 40)
        camera.position.z = 9

        const random = unit(20260917)
        const count = 260
        const positions = new Float32Array(count * 3)
        for (let index = 0; index < count; index += 1) {
          positions[index * 3] = (random() - 0.5) * 16
          positions[index * 3 + 1] = (random() - 0.5) * 9
          positions[index * 3 + 2] = (random() - 0.5) * 8
        }
        geometry = new THREE.BufferGeometry()
        geometry.setAttribute("position", new THREE.BufferAttribute(positions, 3))
        material = new THREE.PointsMaterial({
          color: 0xd4d4d4,
          size: 1.7,
          transparent: true,
          opacity: 0.55,
          depthWrite: false,
          sizeAttenuation: false,
        })
        const points = new THREE.Points(geometry, material)
        scene.add(points)

        const fit = () => {
          const width = el.clientWidth
          const height = el.clientHeight
          if (!width || !height) return
          camera.aspect = width / height
          camera.updateProjectionMatrix()
          webgl.setSize(width, height, false)
        }
        fit()
        observer = new ResizeObserver(fit)
        observer.observe(el)

        const draw = (time: number) => {
          points.rotation.y = time * 0.00004
          points.rotation.x = Math.sin(time * 0.00003) * 0.08
          webgl.render(scene, camera)
        }
        webgl.render(scene, camera)
        stopFrame = watchFrame(el, reduce, draw)
      })
      .catch(() => {
        /* The section stays a flat ink band if WebGL cannot start. */
      })

    return () => {
      state.disposed = true
      stopFrame()
      observer?.disconnect()
      geometry?.dispose()
      material?.dispose()
      renderer?.dispose()
      renderer?.domElement.remove()
    }
  }, [])

  return <div ref={host} aria-hidden className="pointer-events-none absolute inset-0" />
}

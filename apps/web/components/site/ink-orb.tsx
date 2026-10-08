"use client"

import { useEffect, useRef, useState } from "react"
import type { BufferGeometry, Material, WebGLRenderer } from "three"
import { cn } from "cn"
import { watchFrame } from "@/lib/motion/frame"
import { Sphere } from "@/components/site/sphere"

export function InkOrb({ className }: { className?: string }) {
  const host = useRef<HTMLDivElement>(null)
  const [mode, setMode] = useState<"pending" | "ready" | "fallback">("pending")

  useEffect(() => {
    const el = host.current
    if (!el) return
    const state = { disposed: false }
    let stopFrame = () => {}
    let renderer: WebGLRenderer | null = null
    let geometry: BufferGeometry | null = null
    let material: Material | null = null

    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches

    import("three")
      .then((THREE) => {
        if (state.disposed) return
        const width = el.clientWidth || 64
        const height = el.clientHeight || 64
        const webgl = new THREE.WebGLRenderer({
          antialias: true,
          alpha: true,
          powerPreference: "low-power",
        })
        if (!webgl.getContext()) {
          webgl.dispose()
          if (!state.disposed) setMode("fallback")
          return
        }
        renderer = webgl
        webgl.setPixelRatio(Math.min(window.devicePixelRatio, 2))
        webgl.setSize(width, height, false)
        webgl.setClearColor(0x000000, 0)
        webgl.domElement.className = "block size-full"
        el.replaceChildren(webgl.domElement)

        const scene = new THREE.Scene()
        const camera = new THREE.PerspectiveCamera(32, width / height, 0.1, 10)
        camera.position.z = 3.4

        geometry = new THREE.SphereGeometry(1, 64, 64)
        material = new THREE.MeshStandardMaterial({
          color: 0x161616,
          roughness: 0.32,
          metalness: 0.62,
        })
        const mesh = new THREE.Mesh(geometry, material)
        scene.add(mesh)

        const key = new THREE.DirectionalLight(0xffffff, 2.4)
        key.position.set(1.6, 2.2, 2.8)
        scene.add(key)
        const rim = new THREE.DirectionalLight(0xbdbdbd, 1.15)
        rim.position.set(-2.4, -1.2, -0.6)
        scene.add(rim)
        scene.add(new THREE.AmbientLight(0xffffff, 0.28))

        const draw = (time: number) => {
          mesh.rotation.y = time * 0.00035
          mesh.rotation.x = 0.35 + Math.sin(time * 0.00022) * 0.18
          webgl.render(scene, camera)
        }

        webgl.render(scene, camera)
        if (!state.disposed) setMode("ready")
        stopFrame = watchFrame(el, reduce, draw)
      })
      .catch(() => {
        if (!state.disposed) setMode("fallback")
      })

    return () => {
      state.disposed = true
      stopFrame()
      geometry?.dispose()
      material?.dispose()
      renderer?.dispose()
      renderer?.domElement.remove()
    }
  }, [])

  return (
    <div className={cn("relative size-16", className)}>
      {mode !== "ready" ? (
        <Sphere className="absolute inset-0 size-full" />
      ) : null}
      <div
        ref={host}
        aria-hidden
        className={cn(
          "absolute inset-0 transition-opacity duration-200 ease-[cubic-bezier(0.23,1,0.32,1)]",
          mode === "ready" ? "opacity-100" : "opacity-0",
        )}
      />
    </div>
  )
}

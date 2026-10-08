"use client"

import { useEffect, useRef } from "react"
import type { BufferGeometry, Group, Material, Vector3, WebGLRenderer } from "three"
import { watchFrame } from "@/lib/motion/frame"

/** Keeps a value inside [-span/2, span/2] without a jump at the seam. */
function wrap(value: number, span: number) {
  const half = span / 2
  return ((((value + half) % span) + span) % span) - half
}

type Atom = [number, number, number]

const molecules: { atoms: Atom[]; bonds: [number, number][] }[] = [
  {
    atoms: [
      [0, 0, 0],
      [0.82, 0.3, 0.08],
      [-0.66, 0.42, -0.16],
      [0.16, -0.74, 0.28],
      [0.34, 0.12, -0.78],
    ],
    bonds: [
      [0, 1],
      [0, 2],
      [0, 3],
      [0, 4],
    ],
  },
  {
    atoms: [
      [0, 0, 0],
      [0.7, 0.16, 0.08],
      [1.28, 0.52, -0.06],
      [1.92, 0.18, 0.14],
      [0.28, 0.62, -0.22],
    ],
    bonds: [
      [0, 1],
      [1, 2],
      [2, 3],
      [0, 4],
    ],
  },
  {
    atoms: Array.from({ length: 6 }, (_, index) => {
      const angle = (index / 6) * Math.PI * 2
      return [Math.cos(angle) * 0.78, Math.sin(angle) * 0.12, Math.sin(angle) * 0.78] as Atom
    }),
    bonds: [
      [0, 1],
      [1, 2],
      [2, 3],
      [3, 4],
      [4, 5],
      [5, 0],
    ],
  },
  {
    atoms: [
      [0, 0, 0],
      [0.74, 0.22, 0],
      [1.36, -0.18, 0.2],
      [-0.58, 0.36, 0.28],
      [0.2, -0.16, 0.76],
    ],
    bonds: [
      [0, 1],
      [1, 2],
      [0, 3],
      [0, 4],
    ],
  },
  {
    atoms: [
      [0, 0.4, 0],
      [-0.55, -0.28, 0.16],
      [0.55, -0.28, -0.16],
    ],
    bonds: [
      [0, 1],
      [0, 2],
    ],
  },
]

export function HeroField() {
  const host = useRef<HTMLDivElement>(null)

  useEffect(() => {
    const el = host.current
    if (!el) return
    const state = { disposed: false }
    let stopFrame = () => {}
    let observer: ResizeObserver | null = null
    let renderer: WebGLRenderer | null = null
    const geometries: BufferGeometry[] = []
    const materials: Material[] = []

    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches

    import("three")
      .then((THREE) => {
        if (state.disposed) return
        const webgl = new THREE.WebGLRenderer({
          antialias: true,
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
        const camera = new THREE.PerspectiveCamera(38, 1, 0.1, 40)
        camera.position.set(0, 0, 13)
        camera.lookAt(0, 0, 0)

        const strand = new THREE.MeshStandardMaterial({
          color: 0x141414,
          roughness: 0.42,
          metalness: 0.38,
        })
        const rung = new THREE.MeshStandardMaterial({
          color: 0x3c6e66,
          roughness: 0.46,
          metalness: 0.22,
        })
        const atom = new THREE.MeshStandardMaterial({
          color: 0x141414,
          roughness: 0.36,
          metalness: 0.45,
        })
        const atomLight = new THREE.MeshStandardMaterial({
          color: 0x3c6e66,
          roughness: 0.4,
          metalness: 0.28,
        })
        materials.push(strand, rung, atom, atomLight)

        const key = new THREE.DirectionalLight(0xffffff, 2.2)
        key.position.set(2.4, 3.2, 4)
        scene.add(key)
        const rim = new THREE.DirectionalLight(0xd8d8d8, 1.05)
        rim.position.set(-3.2, -1.4, -1)
        scene.add(rim)
        scene.add(new THREE.AmbientLight(0xffffff, 0.42))

        const up = new THREE.Vector3(0, 1, 0)
        const rungGeo = new THREE.CylinderGeometry(0.028, 0.028, 1, 6)
        const atomGeo = new THREE.SphereGeometry(0.16, 18, 14)
        geometries.push(rungGeo, atomGeo)

        const placeBond = (group: Group, from: Vector3, to: Vector3, material: Material) => {
          const direction = to.clone().sub(from)
          const length = direction.length()
          if (length < 0.001) return
          const mesh = new THREE.Mesh(rungGeo, material)
          mesh.position.copy(from).add(to).multiplyScalar(0.5)
          mesh.quaternion.setFromUnitVectors(up, direction.normalize())
          mesh.scale.set(1, length, 1)
          group.add(mesh)
        }

        class HelixCurve extends THREE.Curve<Vector3> {
          radius: number
          length: number
          turns: number
          phase: number

          constructor(radius: number, length: number, turns: number, phase: number) {
            super()
            this.radius = radius
            this.length = length
            this.turns = turns
            this.phase = phase
          }

          getPoint(progress: number, target: Vector3 = new THREE.Vector3()) {
            const angle = progress * Math.PI * 2 * this.turns + this.phase
            const y = (progress - 0.5) * this.length
            return target.set(Math.cos(angle) * this.radius, y, Math.sin(angle) * this.radius)
          }
        }

        const makeDna = (phase: number) => {
          const group = new THREE.Group()
          const radius = 0.78
          const length = 6.6
          const turns = 3.25
          for (const offset of [0, Math.PI]) {
            const tube = new THREE.TubeGeometry(
              new HelixCurve(radius, length, turns, phase + offset),
              88,
              0.075,
              8,
              false,
            )
            geometries.push(tube)
            group.add(new THREE.Mesh(tube, strand))
          }
          const rungs = 12
          for (let index = 0; index < rungs; index += 1) {
            const progress = (index + 0.5) / rungs
            const angle = progress * Math.PI * 2 * turns + phase
            const y = (progress - 0.5) * length
            const a = new THREE.Vector3(
              Math.cos(angle) * radius,
              y,
              Math.sin(angle) * radius,
            )
            const b = new THREE.Vector3(
              Math.cos(angle + Math.PI) * radius,
              y,
              Math.sin(angle + Math.PI) * radius,
            )
            placeBond(group, a, b, rung)
          }
          return group
        }

        const makeMolecule = (index: number) => {
          const group = new THREE.Group()
          const recipe = molecules[index % molecules.length]
          const points = recipe.atoms.map((coords) => new THREE.Vector3(...coords))
          points.forEach((point, atomIndex) => {
            const mesh = new THREE.Mesh(atomGeo, atomIndex % 2 === 0 ? atom : atomLight)
            mesh.position.copy(point)
            group.add(mesh)
          })
          for (const [from, to] of recipe.bonds) {
            const start = points[from]
            const end = points[to]
            if (start && end) placeBond(group, start, end, rung)
          }
          group.scale.setScalar(1.15)
          return group
        }

        const scaleDna = (group: Group) => {
          group.scale.setScalar(0.82)
          return group
        }

        const span = 28
        const specs = [
          { group: scaleDna(makeDna(0.4)), x: -11, y: 2.5, z: -1.6, speed: 1.15, tilt: 0.55, spin: 0.22 },
          { group: scaleDna(makeDna(1.7)), x: -2, y: -2.7, z: 0.4, speed: 0.82, tilt: -0.7, spin: -0.16 },
          { group: scaleDna(makeDna(3.1)), x: 8, y: 1.1, z: -2.6, speed: 1.35, tilt: 1.15, spin: 0.14 },
          { group: makeMolecule(0), x: -7.5, y: -1.2, z: 1.3, speed: 1.7, tilt: 0.4, spin: 0.45 },
          { group: makeMolecule(1), x: 7.2, y: 3.4, z: -0.8, speed: 1.25, tilt: -0.3, spin: -0.38 },
          { group: makeMolecule(2), x: 5.5, y: -3.1, z: 0.9, speed: 1.55, tilt: 0.9, spin: 0.5 },
          { group: makeMolecule(3), x: 12, y: 2.2, z: -1.8, speed: 0.95, tilt: -1.1, spin: 0.28 },
          { group: makeMolecule(4), x: -13, y: 0.2, z: 1.8, speed: 1.9, tilt: 0.15, spin: -0.55 },
        ]

        for (const spec of specs) {
          spec.group.position.set(spec.x, spec.y, spec.z)
          spec.group.rotation.z = spec.tilt
          scene.add(spec.group)
        }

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
          const seconds = time * 0.001
          for (const spec of specs) {
            spec.group.position.x = wrap(spec.x - seconds * spec.speed, span)
            spec.group.position.y = spec.y + Math.sin(seconds * 0.35 + spec.x) * 0.16
            spec.group.rotation.y = spec.spin * seconds
          }
          webgl.render(scene, camera)
        }

        webgl.render(scene, camera)
        stopFrame = watchFrame(el, reduce, draw)
      })
      .catch(() => {
        /* The hero stays a flat white field if WebGL cannot start. */
      })

    return () => {
      state.disposed = true
      stopFrame()
      observer?.disconnect()
      for (const geometry of geometries) geometry.dispose()
      for (const material of materials) material.dispose()
      renderer?.dispose()
      renderer?.domElement.remove()
    }
  }, [])

  return <div ref={host} aria-hidden className="pointer-events-none absolute inset-0" />
}

"use client"

import gsap from "gsap"
import { ScrollTrigger } from "gsap/ScrollTrigger"
import { useGSAP } from "@gsap/react"

gsap.registerPlugin(ScrollTrigger, useGSAP)

/** GSAP's strong ease-out. Marketing entrances use this, not CSS ease-in. */
export const easeOut = "power3.out"

export { gsap, ScrollTrigger, useGSAP }

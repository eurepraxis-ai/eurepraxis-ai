"use client"

import { createContext, useContext, type ReactNode } from "react"
import type { ResearchPool } from "@/lib/research/types"

const ResearchPoolContext = createContext<ResearchPool | null>(null)

export function ResearchPoolProvider({
  pool,
  children,
}: {
  pool: ResearchPool | null
  children: ReactNode
}) {
  return <ResearchPoolContext.Provider value={pool}>{children}</ResearchPoolContext.Provider>
}

export function useResearchPool(): ResearchPool | null {
  return useContext(ResearchPoolContext)
}

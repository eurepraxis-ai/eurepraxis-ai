"use client"

import { useState } from "react"
import { cn } from "cn"
import { sampleRun, sampleWeek } from "@/lib/content/site"

export function RunWeek() {
  const [selected, setSelected] = useState<string>(sampleRun.dayId)
  const day = sampleWeek.find((item) => item.id === selected) ?? sampleWeek[3]
  const hasRun = day.id === sampleRun.dayId

  return (
    <div>
      <div className="flex items-baseline justify-between gap-3">
        <p className="text-[15px] font-semibold tracking-tight">Sample desk</p>
        <p className="text-[12px] text-quiet tabular-nums">{sampleRun.weekLabel}</p>
      </div>
      <div className="-mx-1 mt-4 overflow-x-auto">
        <div className="grid min-w-[22rem] grid-cols-7 gap-1" role="group" aria-label="Days">
        {sampleWeek.map((item) => {
          const active = item.id === selected
          return (
            <button
              key={item.id}
              type="button"
              aria-pressed={active}
              onClick={() => setSelected(item.id)}
              className={cn(
                "flex h-14 flex-col items-center justify-center rounded-xl text-[11px] transition-[background-color,color,transform] duration-150 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ink active:scale-[0.96]",
                active ? "bg-contrast text-on-contrast" : "bg-paper text-ink hover:bg-surface",
              )}
            >
              <span className={active ? "text-on-contrast/70" : "text-quiet"}>
                {item.label}
              </span>
              <span className="text-[13px] font-semibold tabular-nums">
                {item.date}
              </span>
            </button>
          )
        })}
        </div>
      </div>
      <div className="mt-4 min-h-[5.5rem] rounded-2xl border border-hairline bg-surface px-3 py-3">
        {hasRun ? (
          <>
            <p className="text-[13px] font-semibold leading-5">{sampleRun.query}</p>
            <p className="mt-1 font-mono text-[11px] text-quiet">{sampleRun.id}</p>
            <p className="mt-2 text-[13px] leading-5 text-quiet">
              Ingest stored 6 papers. Parse finished. Extract stopped, quota exhausted.
            </p>
          </>
        ) : (
          <p className="text-[13px] leading-5 text-quiet">
            No run recorded on {day.label} {day.date}.
          </p>
        )}
      </div>
    </div>
  )
}

"use client"

import { useEffect, useRef, useState } from "react"
import type { InvestigationLive } from "@/lib/research/types"

type Action = "pause" | "cancel" | "resume"

const primary =
  "inline-flex h-11 items-center rounded-full bg-contrast px-4 text-[13px] font-medium text-on-contrast transition-[opacity,transform] duration-150 hover:opacity-90 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ink disabled:opacity-40 motion-safe:active:scale-[0.96]"

const quiet =
  "inline-flex h-11 items-center rounded-full px-4 text-[13px] font-medium text-ink ring-1 ring-hairline transition-[opacity,transform] duration-150 hover:bg-surface focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ink disabled:opacity-40 motion-safe:active:scale-[0.96]"

export function RunControls({
  live,
  onLive,
}: {
  live: InvestigationLive
  onLive: (next: InvestigationLive) => void
}) {
  const [busy, setBusy] = useState<Action | null>(null)
  const [error, setError] = useState<string | undefined>()
  const [armed, setArmed] = useState(false)
  const confirmRef = useRef<HTMLButtonElement>(null)
  const canPause = live.status === "running" || live.status === "accepted"
  const canResume = live.status === "paused" && live.resumable
  const canCancel = canPause || live.status === "paused"
  const canDownload = live.snapshot
  const confirming = armed && canCancel

  useEffect(() => {
    if (confirming) confirmRef.current?.focus()
  }, [confirming])

  if (!canPause && !canResume && !canCancel && !canDownload) return null

  async function send(action: Action) {
    setBusy(action)
    setError(undefined)
    try {
      const response = await fetch(
        `/api/research/${encodeURIComponent(live.research_id)}/${action}`,
        { method: "POST" },
      )
      const body: unknown = await response.json().catch(() => null)
      if (!response.ok || !isLive(body)) {
        setError(detailOf(body))
        return
      }
      onLive(body)
      setArmed(false)
    } catch {
      setError("The research service did not answer.")
    } finally {
      setBusy(null)
    }
  }

  const hint = canResume
    ? "Resume continues from the stage that was not finished."
    : canPause
      ? "Pause saves a snapshot so this investigation can resume later."
      : null

  return (
    <div
      className="mt-6"
      onKeyDown={(event) => {
        if (event.key === "Escape" && confirming && busy === null) {
          event.preventDefault()
          setArmed(false)
        }
      }}
    >
      <div
        role="group"
        aria-label="Investigation controls"
        aria-busy={busy !== null}
        className="flex flex-wrap items-center gap-2"
      >
        {confirming ? (
          <>
            <button
              ref={confirmRef}
              type="button"
              disabled={busy !== null}
              className={primary}
              onClick={() => void send("cancel")}
            >
              {busy === "cancel" ? "Cancelling" : "Cancel for good"}
            </button>
            <button
              type="button"
              disabled={busy !== null}
              className={quiet}
              onClick={() => setArmed(false)}
            >
              Keep this investigation
            </button>
          </>
        ) : (
          <>
            {canResume ? (
              <button
                type="button"
                disabled={busy !== null}
                className={primary}
                onClick={() => void send("resume")}
              >
                {busy === "resume" ? "Resuming" : "Resume"}
              </button>
            ) : null}
            {canPause ? (
              <button
                type="button"
                disabled={busy !== null}
                className={primary}
                onClick={() => void send("pause")}
              >
                {busy === "pause" ? "Pausing" : "Pause and save"}
              </button>
            ) : null}
            {canCancel ? (
              <button
                type="button"
                disabled={busy !== null}
                className={quiet}
                onClick={() => setArmed(true)}
              >
                Cancel investigation
              </button>
            ) : null}
          </>
        )}
        {canDownload ? (
          <a
            href={`/api/research/${encodeURIComponent(live.research_id)}/snapshot`}
            download={`${live.research_id}.tar.gz`}
            className="inline-flex h-11 items-center rounded-full px-3 text-[13px] font-medium text-ink underline decoration-hairline underline-offset-4 hover:decoration-ink focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ink"
          >
            Download snapshot
          </a>
        ) : null}
      </div>
      {confirming ? (
        <p className="mt-2 text-[13px] leading-5 text-quiet">
          Cancel stops this investigation. The tokens already drawn stay spent.
        </p>
      ) : hint ? (
        <p className="mt-2 text-[13px] leading-5 text-quiet">{hint}</p>
      ) : null}
      {error ? (
        <p role="alert" className="mt-2 text-[13px] leading-5 text-ink">
          {error}
        </p>
      ) : null}
    </div>
  )
}

function isLive(value: unknown): value is InvestigationLive {
  if (typeof value !== "object" || value === null) return false
  const row = value as Partial<InvestigationLive>
  return (
    typeof row.research_id === "string" &&
    typeof row.status === "string" &&
    Array.isArray(row.stages)
  )
}

function detailOf(value: unknown): string {
  if (typeof value === "object" && value !== null && "detail" in value) {
    const detail = (value as { detail?: unknown }).detail
    if (typeof detail === "string" && detail.trim()) return detail
  }
  return "That did not work."
}

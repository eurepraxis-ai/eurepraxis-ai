"use client"

import { useEffect, useRef, useState, useSyncExternalStore, type FormEvent, type RefObject } from "react"
import { useRouter } from "next/navigation"
import { ArrowUp, PanelRight, PanelRightClose } from "lucide-react"
import { cn } from "cn"
import { AiReply, useStickToBottom } from "@/components/workspace/ai-reply"
import { stageWord } from "@/lib/research/copy"
import type { BriefMessage, LiveEvent, StageAnswer, StageView } from "@/lib/research/types"

const ASK_KEY = "eurepraxis-ask"

function askCollapsed(): boolean {
  return window.localStorage.getItem(ASK_KEY) === "closed"
}

function subscribeAsk(onChange: () => void) {
  window.addEventListener(ASK_KEY, onChange)
  return () => window.removeEventListener(ASK_KEY, onChange)
}

function askOpenOnServer() {
  return false
}

function writeAsk(collapsed: boolean) {
  window.localStorage.setItem(ASK_KEY, collapsed ? "closed" : "open")
  window.dispatchEvent(new Event(ASK_KEY))
}

export function useAskRail() {
  const collapsed = useSyncExternalStore(subscribeAsk, askCollapsed, askOpenOnServer)
  return {
    collapsed,
    toggle: () => writeAsk(!collapsed),
    open: () => writeAsk(false),
  }
}

export function StageAsk({
  researchId,
  stages,
  events,
  stageName,
  onStage,
  inputRef,
  collapsed,
  onToggle,
}: {
  researchId: string
  stages: StageView[]
  events: LiveEvent[]
  stageName: string
  onStage: (name: string) => void
  inputRef: RefObject<HTMLTextAreaElement | null>
  collapsed: boolean
  onToggle: () => void
}) {
  const router = useRouter()
  const logRef = useRef<HTMLDivElement>(null)
  const [threads, setThreads] = useState<Record<string, BriefMessage[]>>({})
  const [draft, setDraft] = useState("")
  const [pending, setPending] = useState(false)
  const [error, setError] = useState<string>()
  const [scripted, setScripted] = useState(false)
  const stage = stages.find((item) => item.name === stageName) ?? stages[0]
  const messages = stage ? (threads[stage.name] ?? []) : []
  const reports = events.filter((event) => event.stage === stage?.name)

  useEffect(() => {
    const node = logRef.current
    if (node) node.scrollTop = node.scrollHeight
  }, [messages.length, stageName])

  useStickToBottom(logRef, collapsed || !stage ? -1 : `${stage.name}:${messages.length}`)

  async function onSubmit(event: FormEvent) {
    event.preventDefault()
    if (!stage) return
    const name = stage.name
    const content = draft.trim()
    if (!content) {
      setError("Enter a question.")
      return
    }
    const history: BriefMessage[] = [...messages, { role: "user", content }]
    setThreads((current) => ({ ...current, [name]: history }))
    setDraft("")
    setPending(true)
    setError(undefined)
    try {
      const response = await fetch(`/api/research/${encodeURIComponent(researchId)}/ask`, {
        method: "POST",
        headers: { "content-type": "application/json", accept: "application/json" },
        body: JSON.stringify({ stage: name, messages: history }),
      })
      if (response.status === 401) {
        router.push("/sign-in")
        return
      }
      const body: unknown = await response.json().catch(() => null)
      if (!response.ok || !isAnswer(body)) {
        setError(detail(body, "The stage question did not answer."))
        return
      }
      setScripted(body.source === "script")
      setThreads((current) => ({
        ...current,
        [name]: [...history, { role: "assistant", content: body.reply }],
      }))
    } catch {
      setError("The stage question did not answer.")
    } finally {
      setPending(false)
    }
  }

  const toggle = (
    <button
      type="button"
      className="grid size-11 shrink-0 place-items-center text-quiet hover:text-ink focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ink"
      aria-expanded={!collapsed}
      aria-controls="stage-ask"
      aria-label={collapsed ? "Show stage questions" : "Hide stage questions"}
      onClick={onToggle}
    >
      {collapsed ? (
        <PanelRight aria-hidden strokeWidth={2} className="size-4" />
      ) : (
        <PanelRightClose aria-hidden strokeWidth={2} className="size-4" />
      )}
    </button>
  )

  return (
    <aside
      id="stage-ask"
      aria-label="Stage questions"
      className={cn(
        "flex h-full shrink-0 flex-col overflow-hidden border-l border-hairline bg-paper transition-[width] duration-200 motion-reduce:transition-none",
        collapsed
          ? "w-16"
          : "absolute inset-y-0 right-0 z-30 w-[min(22rem,calc(100%-1rem))] shadow-[-12px_0_32px_rgba(20,20,20,0.08)] xl:static xl:w-[22rem] xl:shadow-none",
      )}
    >
      <div
        className={cn(
          "flex shrink-0 items-center",
          collapsed ? "justify-center px-2 pt-3" : "gap-2 border-b border-hairline px-3 py-3",
        )}
      >
        {toggle}
        {collapsed ? null : (
          <h2
            id="stage-ask-title"
            className="min-w-0 flex-1 text-[13px] font-medium tracking-[0.12em] text-quiet uppercase"
          >
            Ask about a stage
          </h2>
        )}
      </div>
      {collapsed || !stage ? (
        collapsed ? null : (
          <p className="px-4 py-4 text-[13px] leading-5 text-quiet">No stage is available to ask about.</p>
        )
      ) : (
        <div id="stage-ask-panel" className="flex min-h-0 flex-1 flex-col overflow-hidden">
          <div className="shrink-0 border-b border-hairline px-4 py-3">
            <p className="text-[13px] leading-5 text-quiet text-pretty">
              Ask while the investigation runs. This does not change the search or spend hosted tokens.
            </p>
            <label htmlFor="ask-stage" className="mt-3 block text-[13px] text-quiet">
              Stage
            </label>
            <select
              id="ask-stage"
              value={stage.name}
              disabled={pending}
              onChange={(event) => onStage(event.target.value)}
              className="mt-1 h-11 w-full rounded-[12px] bg-surface px-3 text-[14px] text-ink focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ink"
            >
              {stages.map((item) => (
                <option key={item.name} value={item.name}>
                  {item.label} — {stageWord(item.status)}
                </option>
              ))}
            </select>
          </div>
          <div ref={logRef} className="min-h-0 flex-1 overflow-y-auto overscroll-y-contain px-4 py-4">
            <p className="text-[15px] leading-6 text-pretty">
              <span className="font-medium">{stage.label}.</span>{" "}
              <span className="text-quiet">{stage.work}</span>
            </p>
            {reports.length > 0 ? (
              <ul className="mt-3 space-y-2 text-[13px] leading-5 text-quiet">
                {reports.map((event, index) => (
                  <li key={`${event.timestamp ?? "t"}-${index}`}>{event.sentence}</li>
                ))}
              </ul>
            ) : (
              <p className="mt-3 text-[13px] leading-5 text-quiet">This stage has not reported yet.</p>
            )}
            {messages.length > 0 ? (
              <ol aria-label={`Questions about ${stage.label}`} className="mt-4 space-y-3">
                {messages.map((message, index) => {
                  const latest =
                    message.role === "assistant" &&
                    messages.findLastIndex((item) => item.role === "assistant") === index
                  return (
                    <li
                      key={`${message.role}-${index}`}
                      className={message.role === "user" ? "flex justify-end" : ""}
                    >
                      <p
                        className={cn(
                          "max-w-[85%] text-[15px] leading-6 text-pretty",
                          message.role === "user" && "rounded-[12px] bg-surface px-3 py-2",
                        )}
                      >
                        <span className="mb-0.5 block text-[11px] font-medium tracking-[0.08em] text-quiet uppercase">
                          {message.role === "user" ? "You" : "Answer"}
                        </span>
                        {latest ? <AiReply text={message.content} /> : message.content}
                      </p>
                    </li>
                  )
                })}
              </ol>
            ) : null}
            <p className="sr-only" aria-live="polite">
              {messages.at(-1)?.role === "assistant" ? messages.at(-1)?.content : ""}
            </p>
          </div>
          <form onSubmit={onSubmit} className="shrink-0 border-t border-hairline px-4 py-3">
            <fieldset disabled={pending} aria-busy={pending} className="min-w-0 border-0 p-0">
              {scripted ? (
                <p className="mb-2 text-[13px] leading-5 text-quiet">
                  The briefing model is not configured. The answer uses the stage notes.
                </p>
              ) : null}
              {error ? (
                <p role="alert" className="mb-2 text-[13px] leading-5 text-priority">
                  {error}
                </p>
              ) : null}
              <label htmlFor="stage-question" className="sr-only">
                Question about {stage.label}
              </label>
              <textarea
                ref={inputRef}
                id="stage-question"
                rows={3}
                maxLength={2000}
                value={draft}
                placeholder={`Ask about ${stage.label}`}
                aria-invalid={error ? true : undefined}
                onChange={(event) => {
                  setDraft(event.target.value)
                  if (error) setError(undefined)
                }}
                onKeyDown={(event) => {
                  if (event.key === "Enter" && !event.shiftKey) {
                    event.preventDefault()
                    event.currentTarget.form?.requestSubmit()
                  }
                }}
                className="w-full resize-none rounded-[12px] bg-surface px-3 py-2 text-[15px] leading-6 text-ink placeholder:text-quiet focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ink"
              />
              <div className="mt-2 flex items-center justify-between gap-3">
                <p className="text-[13px] leading-5 text-quiet">
                  {pending
                    ? "Asking about this stage."
                    : stage.status === "paused"
                      ? `${stageWord(stage.status)}. Resume to continue this stage.`
                      : `${stageWord(stage.status)}. The run keeps going.`}
                </p>
                <button
                  type="submit"
                  aria-label={pending ? "Sending the question" : `Ask about ${stage.label}`}
                  className="grid size-11 shrink-0 place-items-center rounded-full bg-contrast text-on-contrast transition-[opacity,transform] duration-150 hover:opacity-90 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ink disabled:opacity-50 motion-safe:active:scale-[0.96]"
                >
                  <ArrowUp aria-hidden strokeWidth={2} className="size-4" />
                </button>
              </div>
            </fieldset>
          </form>
        </div>
      )}
    </aside>
  )
}

function isAnswer(value: unknown): value is StageAnswer {
  if (typeof value !== "object" || value === null) return false
  const body = value as Partial<StageAnswer>
  return typeof body.reply === "string" && (body.source === "model" || body.source === "script")
}

function detail(body: unknown, fallback: string): string {
  if (typeof body === "object" && body !== null && "detail" in body) {
    const value = body.detail
    if (typeof value === "string" && value) return value
  }
  return fallback
}

"use client"

import { useEffect, useRef, useState, type FormEvent, type RefObject } from "react"
import Link from "next/link"
import { useRouter } from "next/navigation"
import { useActionState } from "react"
import { useFormStatus } from "react-dom"
import { ArrowUp, Search } from "lucide-react"
import { cn } from "cn"
import { AiReply, useStickToBottom } from "@/components/workspace/ai-reply"
import { useResearchPool } from "@/components/workspace/research-pool"
import { startResearch, type StartState } from "@/lib/research/actions"
import { formatTokens } from "@/lib/research/copy"
import { estimateLabel, HOSTED_TOKENS_PER_PAPER } from "@/lib/research/estimate"
import type { Brief, BriefMessage, ChatRecord, ResearchPool, TopicSuggestions } from "@/lib/research/types"

const STARTERS = [
  "Does hydroxyurea reduce vaso-occlusive crises in sickle cell disease?",
  "Is metformin better than lifestyle change alone for new type 2 diabetes?",
  "What factors are most associated with cervical cancer progression?",
  "Has malaria incidence risen or fallen across southern Africa?",
]

const initial: StartState = {}

function runPlan(limit: number, limitOk: boolean, pool: ResearchPool | null): string {
  if (!limitOk) return "Choose between 1 and 100 papers."
  const papers = limit === 1 ? "paper" : "papers"
  const cost = limit * HOSTED_TOKENS_PER_PAPER
  const base = `${formatTokens(cost)} tokens · ${estimateLabel(limit)} for ${limit} ${papers}`
  if (!pool) return base
  if (pool.token_allowance === 0) {
    return `${base}. ${pool.name} has no hosted pool.`
  }
  if (pool.tokens_remaining < cost) {
    return `${base}. ${formatTokens(pool.tokens_remaining)} remain on ${pool.name}.`
  }
  return `${base}. Drawn from ${pool.name}.`
}

export function Composer({ initialChat = null }: { initialChat?: ChatRecord | null }) {
  const router = useRouter()
  const [startState, startAction] = useActionState(startResearch, initial)
  const [chatId, setChatId] = useState(initialChat?.chat_id ?? null)
  const [researchId, setResearchId] = useState(initialChat?.research_id ?? null)
  const [phase, setPhase] = useState<"ask" | "talk">(
    initialChat && initialChat.messages.length > 0 ? "talk" : "ask",
  )
  const [seed, setSeed] = useState("")
  const [reply, setReply] = useState("")
  const [limitText, setLimitText] = useState(String(initialChat?.limit ?? 15))
  const [messages, setMessages] = useState<BriefMessage[]>(initialChat?.messages ?? [])
  const [brief, setBrief] = useState<Brief | null>(initialChat ? briefFromChat(initialChat) : null)
  const [accepted, setAccepted] = useState(
    Boolean(initialChat?.ready && initialChat.seed && !initialChat.research_id),
  )
  const [seedDraft, setSeedDraft] = useState(
    initialChat?.seed ??
      initialChat?.messages.find((message) => message.role === "user")?.content ??
      "",
  )
  const [pending, setPending] = useState(false)
  const [error, setError] = useState<string>()
  const [errorField, setErrorField] = useState<"question" | "limit">()
  const [topics, setTopics] = useState(STARTERS)
  const limitEdited = useRef(false)
  const seedEdited = useRef(false)
  const replyRef = useRef<HTMLTextAreaElement>(null)
  const seedRef = useRef<HTMLTextAreaElement>(null)
  const logRef = useRef<HTMLDivElement>(null)
  const seen = useRef(0)

  const pool = useResearchPool()
  const limit = Number(limitText)
  const limitOk = Number.isInteger(limit) && limit >= 1 && limit <= 100
  const plan = runPlan(limit, limitOk, pool)
  // Before the attempt as well as after it. The API refuses with a clear 402,
  // but letting someone write a question and press send to find that out is a
  // worse way to learn their workspace has no pool.
  const unaffordable = Boolean(
    pool && limitOk && pool.tokens_remaining < limit * HOSTED_TOKENS_PER_PAPER,
  )
  const needsPlan = unaffordable || Boolean(startState.needsPlan)

  useEffect(() => {
    if (messages.length === seen.current) return
    seen.current = messages.length
    const node = logRef.current
    if (node) node.scrollTop = node.scrollHeight
    if (messages.at(-1)?.role === "assistant" && !accepted) replyRef.current?.focus()
  }, [messages, accepted])

  useStickToBottom(logRef, phase === "talk" ? messages.length : -1)

  useEffect(() => {
    if (accepted) seedRef.current?.focus()
  }, [accepted])

  useEffect(() => {
    let stopped = false
    void fetch("/api/research/suggestions", { cache: "no-store" })
      .then(async (response) => {
        if (!response.ok) return
        const body: unknown = await response.json().catch(() => null)
        if (!stopped && isTopics(body)) setTopics(body.suggestions)
      })
      .catch(() => undefined)
    return () => {
      stopped = true
    }
  }, [])

  async function discuss(content: string) {
    if (!limitOk) {
      setError("Choose between 1 and 100 papers.")
      setErrorField("limit")
      return
    }
    const prior = messages
    setPending(true)
    setError(undefined)
    setErrorField(undefined)
    setMessages([...prior, { role: "user", content }])
    setPhase("talk")
    try {
      const path = chatId
        ? `/api/research/chats/${encodeURIComponent(chatId)}`
        : "/api/research/chats"
      const response = await fetch(path, {
        method: "POST",
        headers: { "content-type": "application/json", accept: "application/json" },
        body: JSON.stringify({ content, limit }),
      })
      if (response.status === 401) {
        router.push("/sign-in")
        return
      }
      const body: unknown = await response.json().catch(() => null)
      if (!response.ok || !isChat(body)) {
        if (chatId) {
          setMessages(prior)
          setReply(content)
        } else {
          setPhase("ask")
          setMessages([])
          setSeed(content)
        }
        setError(detail(body, "The briefing did not answer."))
        return
      }
      setChatId(body.chat_id)
      setResearchId(body.research_id)
      setBrief(briefFromChat(body))
      setMessages(body.messages)
      setAccepted(Boolean(body.ready && body.seed && !body.research_id))
      if (!limitEdited.current) setLimitText(String(body.limit))
      if (body.ready && body.seed && !seedEdited.current) setSeedDraft(body.seed)
      if (chatId) router.refresh()
      else router.push(`/home/chat/${body.chat_id}`)
    } catch {
      if (chatId) {
        setMessages(prior)
        setReply(content)
      } else {
        setPhase("ask")
        setMessages([])
        setSeed(content)
      }
      setError("The briefing did not answer.")
    } finally {
      setPending(false)
    }
  }

  function onAsk(event: FormEvent) {
    event.preventDefault()
    const question = seed.trim()
    if (!question) {
      setError("Enter a question.")
      setErrorField("question")
      return
    }
    if (messages.length === 0) setSeedDraft(question)
    setReply("")
    void discuss(question)
  }

  function onReply(event: FormEvent) {
    event.preventDefault()
    const content = reply.trim()
    if (!content) {
      setError("Enter a message.")
      setErrorField("question")
      return
    }
    setReply("")
    void discuss(content)
  }

  function useAsWritten() {
    setAccepted(true)
    if (!seedEdited.current) {
      const question = messages.find((message) => message.role === "user")?.content ?? seed
      setSeedDraft(question)
    }
  }

  function askTopic(question: string) {
    if (!chatId && messages.length === 0) setSeedDraft(question)
    setSeed(question)
    setReply("")
    void discuss(question)
  }

  function reset() {
    if (chatId) {
      router.push("/home")
      return
    }
    setPhase("ask")
    setMessages([])
    setBrief(null)
    setAccepted(false)
    setError(undefined)
    setErrorField(undefined)
    setReply("")
    setSeed("")
    seedEdited.current = false
    limitEdited.current = false
  }

  const ideas = (brief?.suggestions ?? []).filter((item) => item.trim())
  const chatTitle = brief?.title?.trim() || "Briefing"
  const latestAssistant = messages.reduce(
    (found, message, index) => (message.role === "assistant" ? index : found),
    -1,
  )

  return phase === "ask" ? (
    <div className="flex min-h-0 w-full flex-1 flex-col items-center justify-center overflow-y-auto px-4 py-10 sm:px-6">
      <div className="flex w-full max-w-2xl flex-col items-center">
        <h1
          id="investigate-title"
          className="text-center text-[1.75rem] font-semibold tracking-[-0.02em] text-balance sm:text-[2rem]"
        >
          What should we investigate?
        </h1>
        <p className="mt-3 max-w-md text-center text-[15px] leading-6 text-quiet text-pretty">
          The search starts only after you confirm the question.
        </p>
        <form onSubmit={onAsk} className="mt-6 w-full" noValidate>
          <ComposerBar
            id="seed"
            label="Research question"
            value={seed}
            placeholder="Ask a research question"
            pending={pending}
            submitLabel={pending ? "Discussing the question" : "Discuss this question"}
            error={error}
            errorId="question-error"
            questionInvalid={errorField === "question"}
            limitInvalid={errorField === "limit" || !limitOk}
            limitText={limitText}
            plan={plan}
            planId="run-plan"
            needsPlan={needsPlan}
            onChange={(value) => {
              setSeed(value)
              if (error) {
                setError(undefined)
                setErrorField(undefined)
              }
            }}
            onLimit={(value) => {
              limitEdited.current = true
              setLimitText(value)
              if (errorField === "limit") {
                setError(undefined)
                setErrorField(undefined)
              }
            }}
          />
        </form>
        <ul aria-label="Suggested research questions" className="mt-4 w-full">
          {topics.map((topic) => (
            <li key={topic}>
              <button
                type="button"
                disabled={pending}
                className="flex min-h-11 w-full items-center gap-3 rounded-xl px-3 py-2 text-left text-[15px] leading-6 text-ink hover:bg-surface focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ink disabled:opacity-50"
                onClick={() => askTopic(topic)}
              >
                <Search aria-hidden strokeWidth={2} className="size-4 shrink-0 text-quiet" />
                <span className="text-pretty">{topic}</span>
              </button>
            </li>
          ))}
        </ul>
        <p className="mt-6 text-center text-[13px] leading-5 text-quiet text-pretty">
          Tokens are drawn only when the investigation starts, and returned if it does not. The time
          is a plan from the paper count.
        </p>
      </div>
    </div>
  ) : (
    <div className="flex min-h-0 w-full flex-1 flex-col">
      <h1 className="sr-only">{chatTitle}</h1>
      <div ref={logRef} className="min-h-0 flex-1 overflow-y-auto">
        <ol aria-label="Briefing" className="mx-auto flex w-full max-w-3xl flex-col gap-6 px-4 py-8 sm:px-6">
          {messages.map((message, index) => {
            const mine = message.role === "user"
            const showIdeas = !mine && index === messages.length - 1 && ideas.length > 0
            return (
              <li key={`${message.role}-${index}`} className={mine ? "flex justify-end" : undefined}>
                <div className={cn(mine ? "max-w-[min(32rem,85%)]" : "w-full")}>
                  <p
                    className={cn(
                      "text-[15px] leading-7 text-pretty whitespace-pre-wrap",
                      mine && "rounded-[20px] bg-surface px-4 py-3",
                    )}
                  >
                    <span className="sr-only">{mine ? "You" : "Briefing"}</span>
                    {!mine && index === latestAssistant ? (
                      <AiReply text={message.content} />
                    ) : (
                      message.content
                    )}
                  </p>
                  {showIdeas ? (
                    <ul aria-label="Suggested research questions" className="mt-4">
                      {ideas.map((topic) => (
                        <li key={topic}>
                          <button
                            type="button"
                            disabled={pending}
                            className="flex min-h-11 w-full items-start gap-3 rounded-xl px-1 py-2 text-left text-[15px] leading-6 hover:bg-surface focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ink disabled:opacity-50"
                            onClick={() => askTopic(topic)}
                          >
                            <Search aria-hidden strokeWidth={2} className="mt-1 size-4 shrink-0 text-quiet" />
                            <span className="text-pretty">{topic}</span>
                          </button>
                        </li>
                      ))}
                    </ul>
                  ) : null}
                </div>
              </li>
            )
          })}
        </ol>
      </div>
      <p className="sr-only" aria-live="polite">
        {messages.at(-1)?.role === "assistant" ? messages.at(-1)?.content : ""}
      </p>
      <div className="shrink-0 px-4 pt-2 pb-4 sm:px-6">
        <div className="mx-auto w-full max-w-3xl">
          {brief?.source === "script" ? (
            <p className="mb-3 text-[13px] leading-5 text-quiet text-pretty">
              The briefing model is not configured. You can still confirm the question you wrote.
            </p>
          ) : null}
          {researchId ? (
            <p className="mb-3">
              <a
                href={`/home/${encodeURIComponent(researchId)}`}
                className="text-[15px] font-medium underline decoration-hairline underline-offset-4 hover:decoration-ink focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-ink"
              >
                Open the investigation
              </a>
            </p>
          ) : accepted ? (
            <form action={startAction} className="mb-3">
              {chatId ? <input type="hidden" name="chat_id" value={chatId} /> : null}
              {pool?.id ? <input type="hidden" name="workspace_id" value={pool.id} /> : null}
              <label htmlFor="confirmed-seed" className="text-[13px] font-medium">
                Europe PMC query
              </label>
              <textarea
                ref={seedRef}
                id="confirmed-seed"
                name="seed"
                required
                rows={3}
                maxLength={2000}
                value={seedDraft}
                aria-invalid={startState.field === "seed" ? true : undefined}
                aria-describedby="confirm-plan"
                onChange={(event) => {
                  seedEdited.current = true
                  setSeedDraft(event.target.value)
                }}
                className="mt-2 w-full resize-none rounded-[12px] bg-surface px-3 py-2 text-[15px] leading-6 text-ink focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ink"
              />
              {brief && brief.notes.length > 0 ? (
                <ul className="mt-2 space-y-1 text-[13px] leading-5 text-quiet">
                  {brief.notes.map((note) => (
                    <li key={note}>{note}</li>
                  ))}
                </ul>
              ) : null}
              <div className="mt-3">
                <Papers
                  limitText={limitText}
                  named
                  onLimit={(value) => {
                    limitEdited.current = true
                    setLimitText(value)
                  }}
                  plan={`${plan}. Tokens are drawn when this starts.`}
                  planId="confirm-plan"
                />
              </div>
              {startState.error ? (
                <p role="alert" className="mt-2 text-[13px] leading-5 text-priority">
                  {startState.error}
                </p>
              ) : null}
              {needsPlan ? (
                <p className="mt-2 text-[13px] leading-5 text-pretty text-quiet">
                  <Link
                    href="/home/settings"
                    className="font-medium text-ink underline decoration-hairline underline-offset-4 hover:decoration-ink focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-ink"
                  >
                    Add a plan
                  </Link>{" "}
                  for hosted runs, or run this question on your own machine with the CLI.
                </p>
              ) : null}
              <StartButton disabled={!limitOk || unaffordable} />
            </form>
          ) : null}
          <form onSubmit={onReply} noValidate>
            <ComposerBar
              id="reply"
              inputRef={replyRef}
              label="Reply"
              value={reply}
              placeholder="Add a boundary, or confirm the question"
              pending={pending}
              submitLabel={pending ? "Sending reply" : "Send reply"}
              error={error}
              errorId="reply-error"
              questionInvalid={errorField === "question"}
              limitInvalid={errorField === "limit" || !limitOk}
              limitText={limitText}
              plan={plan}
              planId="reply-plan"
              showPapers={!accepted}
              onChange={(value) => {
                setReply(value)
                if (error) {
                  setError(undefined)
                  setErrorField(undefined)
                }
              }}
              onLimit={(value) => {
                limitEdited.current = true
                setLimitText(value)
                if (errorField === "limit") {
                  setError(undefined)
                  setErrorField(undefined)
                }
              }}
            />
          </form>
          <div className="mt-2 flex flex-wrap items-center justify-between gap-x-4 gap-y-1 px-1">
            {researchId ? null : accepted ? (
              <p className="text-[13px] leading-5 text-quiet">
                Reply to change the query. Starting uses the query above.
              </p>
            ) : (
              <button
                type="button"
                className="h-11 text-[13px] text-quiet underline decoration-hairline underline-offset-4 hover:text-ink focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ink"
                onClick={useAsWritten}
              >
                Search this question as written
              </button>
            )}
            <button
              type="button"
              className="h-11 text-[13px] text-quiet hover:text-ink focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ink"
              onClick={reset}
            >
              New question
            </button>
          </div>
          <p className="mt-1 px-1 text-[13px] leading-5 text-quiet text-pretty">
            Tokens are drawn only when the investigation starts, and returned if it does not.
          </p>
        </div>
      </div>
    </div>
  )
}

function ComposerBar({
  id,
  inputRef,
  label,
  value,
  placeholder,
  pending,
  submitLabel,
  error,
  errorId,
  questionInvalid,
  limitInvalid,
  limitText,
  plan,
  planId,
  needsPlan = false,
  showPapers = true,
  onChange,
  onLimit,
}: {
  id: string
  inputRef?: RefObject<HTMLTextAreaElement | null>
  label: string
  value: string
  placeholder: string
  pending: boolean
  submitLabel: string
  error?: string
  errorId: string
  questionInvalid: boolean
  limitInvalid: boolean
  limitText: string
  plan: string
  planId: string
  needsPlan?: boolean
  showPapers?: boolean
  onChange: (value: string) => void
  onLimit: (value: string) => void
}) {
  const localRef = useRef<HTMLTextAreaElement>(null)
  const areaRef = inputRef ?? localRef
  const limitId = `${id}-papers`
  useEffect(() => {
    const node = areaRef.current
    if (!node) return
    node.style.height = "auto"
    node.style.height = `${Math.min(node.scrollHeight, 160)}px`
  }, [areaRef, value])

  const described = [showPapers ? planId : undefined, error ? errorId : undefined]
    .filter(Boolean)
    .join(" ")

  return (
    <fieldset disabled={pending} aria-busy={pending} className="min-w-0 border-0 p-0">
      <label htmlFor={id} className="sr-only">
        {label}
      </label>
      <div className="flex items-end gap-2 rounded-[28px] bg-surface py-1.5 pr-1.5 pl-4 shadow-[0_1px_2px_rgba(20,20,20,0.04),0_12px_32px_-20px_rgba(20,20,20,0.28)] ring-1 ring-hairline focus-within:outline-2 focus-within:outline-offset-2 focus-within:outline-ink">
        <textarea
          ref={areaRef}
          id={id}
          required
          rows={1}
          maxLength={2000}
          value={value}
          placeholder={placeholder}
          aria-invalid={questionInvalid && error ? true : undefined}
          aria-describedby={described || undefined}
          onChange={(event) => onChange(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === "Enter" && !event.shiftKey) {
              event.preventDefault()
              event.currentTarget.form?.requestSubmit()
            }
          }}
          className="max-h-40 min-h-11 flex-1 resize-none bg-transparent py-2.5 text-[15px] leading-6 text-ink outline-none placeholder:text-quiet"
        />
        {showPapers ? (
          <div className="mb-1.5 flex items-center gap-1.5">
            <label htmlFor={limitId} className="text-[13px] text-quiet">
              Papers
            </label>
            <input
              id={limitId}
              type="number"
              inputMode="numeric"
              min={1}
              max={100}
              required
              value={limitText}
              aria-invalid={limitInvalid ? true : undefined}
              aria-describedby={planId}
              onChange={(event) => onLimit(event.target.value)}
              className="h-9 w-14 rounded-lg border border-hairline bg-paper px-2 text-[13px] text-ink tabular-nums outline-none focus-visible:border-ink focus-visible:ring-[3px] focus-visible:ring-ink/10"
            />
          </div>
        ) : null}
        <button
          type="submit"
          aria-label={submitLabel}
          className="mb-0.5 grid size-11 shrink-0 place-items-center rounded-full bg-contrast text-on-contrast transition-[opacity,transform] duration-150 hover:opacity-90 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ink disabled:opacity-50 motion-safe:active:scale-[0.96]"
        >
          <ArrowUp aria-hidden strokeWidth={2} className="size-4" />
        </button>
      </div>
      {showPapers ? (
        <p id={planId} className="mt-2 px-4 text-[13px] leading-5 text-pretty text-quiet tabular-nums">
          {plan}
        </p>
      ) : null}
      {pending ? (
        <p role="status" className="mt-1 px-4 text-[13px] leading-5 text-quiet">
          Asking for a briefing.
        </p>
      ) : null}
      {error ? (
        <p id={errorId} role="alert" className="mt-1 px-4 text-[13px] leading-5 text-priority">
          {error}
        </p>
      ) : null}
      {/* A run nothing can pay for is the one error with an obvious next step.
          Without this the message is accurate and the screen is a dead end. */}
      {needsPlan ? (
        <p className="mt-1 px-4 text-[13px] leading-5 text-pretty text-quiet">
          <Link
            href="/home/settings"
            className="font-medium text-ink underline decoration-hairline underline-offset-4 hover:decoration-ink focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-ink"
          >
            Add a plan
          </Link>{" "}
          for hosted runs, or run this question on your own machine with the CLI.
        </p>
      ) : null}
    </fieldset>
  )
}

function Papers({
  limitText,
  onLimit,
  plan,
  named = false,
  planId = "run-plan",
}: {
  limitText: string
  onLimit: (value: string) => void
  plan: string
  named?: boolean
  planId?: string
}) {
  const fieldId = named ? "confirmed-limit" : "limit"
  return (
    <div className="min-w-0 flex-1">
      <div className="flex items-center gap-2">
        <label htmlFor={fieldId} className="text-[13px] text-quiet">
          Papers
        </label>
        <input
          id={fieldId}
          name={named ? "limit" : undefined}
          type="number"
          inputMode="numeric"
          min={1}
          max={100}
          required
          value={limitText}
          aria-describedby={planId}
          onChange={(event) => onLimit(event.target.value)}
          className="h-8 w-16 rounded-lg border border-hairline bg-paper px-2 text-[13px] text-ink outline-none focus-visible:border-ink focus-visible:ring-[3px] focus-visible:ring-ink/10"
        />
      </div>
      <p id={planId} className="mt-1.5 text-[13px] leading-5 text-pretty text-quiet tabular-nums">
        {plan}
      </p>
    </div>
  )
}

function StartButton({ disabled }: { disabled: boolean }) {
  const { pending } = useFormStatus()
  return (
    <button
      type="submit"
      disabled={disabled || pending}
      aria-busy={pending}
      className="mt-3 inline-flex h-11 items-center rounded-full bg-contrast px-4 text-[14px] font-medium text-on-contrast transition-[opacity,transform] duration-150 hover:opacity-90 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ink disabled:opacity-50 motion-safe:active:scale-[0.96]"
    >
      {pending ? "Starting investigation" : "Start investigation"}
    </button>
  )
}

function briefFromChat(chat: ChatRecord): Brief {
  const reply = [...chat.messages].reverse().find((message) => message.role === "assistant")
  return {
    reply: reply?.content ?? "",
    ready: chat.ready,
    seed: chat.seed,
    limit: chat.limit,
    notes: chat.notes ?? [],
    title: chat.title,
    suggestions: chat.suggestions ?? [],
    source: chat.source,
  }
}

function isChat(value: unknown): value is ChatRecord {
  if (typeof value !== "object" || value === null) return false
  const body = value as Partial<ChatRecord>
  return (
    typeof body.chat_id === "string" &&
    Array.isArray(body.messages) &&
    typeof body.ready === "boolean" &&
    (body.source === "model" || body.source === "script")
  )
}

function isTopics(value: unknown): value is TopicSuggestions {
  if (typeof value !== "object" || value === null) return false
  const body = value as Partial<TopicSuggestions>
  return (
    Array.isArray(body.suggestions) &&
    body.suggestions.length > 0 &&
    body.suggestions.every((item) => typeof item === "string" && item.trim().length > 0)
  )
}

function detail(body: unknown, fallback: string): string {
  if (typeof body === "object" && body !== null && "detail" in body) {
    const value = body.detail
    if (typeof value === "string" && value) return value
    if (Array.isArray(value)) return fallback
  }
  return fallback
}

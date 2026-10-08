export type Estimate = {
  low_minutes: number
  high_minutes: number
  label: string
  stages_done: number
  stages_total: number
}

export type StageView = {
  name: string
  label: string
  work: string
  status: "waiting" | "running" | "done" | "failed" | "paused" | string
  detail: string | null
}

export type LiveEvent = {
  event: string
  stage: string | null
  status: string | null
  detail: string | null
  timestamp: string | null
  sentence: string
}

export type InvestigationSummary = {
  research_id: string
  seed: string
  status: string
  limit: number
  created_at: string | null
  estimate: Estimate
}

export type InvestigationLive = InvestigationSummary & {
  tokens_charged: number
  papers: number
  stages: StageView[]
  events: LiveEvent[]
  report_ready: boolean
  snapshot: boolean
  resumable: boolean
  elapsed_minutes: number | null
}

export type WorkspaceAccount = {
  name: string
  email: string
  plan: string
  tokens_remaining: number
}

export type BriefMessage = {
  role: "user" | "assistant"
  content: string
}

export type Brief = {
  reply: string
  ready: boolean
  seed: string | null
  limit: number
  notes: string[]
  title?: string | null
  suggestions?: string[]
  source: "model" | "script"
}

export type TopicSuggestions = {
  suggestions: string[]
  source: "model" | "script"
}

export type ChatSummary = {
  chat_id: string
  title: string | null
  preview: string
  updated_at: string
  research_id: string | null
}

export type ChatRecord = {
  chat_id: string
  title: string | null
  messages: BriefMessage[]
  limit: number
  ready: boolean
  seed: string | null
  notes: string[]
  suggestions: string[]
  source: "model" | "script"
  research_id: string | null
  updated_at: string
}

export type StageAnswer = {
  reply: string
  source: "model" | "script"
}

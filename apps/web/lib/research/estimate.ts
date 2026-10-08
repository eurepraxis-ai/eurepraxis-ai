/**
 * The same plan as `eurepraxis_api.services.live`.
 *
 * Ingest, parse, and extract take 1.5 minutes per paper. Each later stage takes
 * 2 minutes. The range is 80–125% of what remains. After half a minute, the
 * remainder bends toward the observed pace, clamped between half and triple
 * the plan so one fast stage cannot zero the rest.
 */

export const HOSTED_TOKENS_PER_PAPER = 10_000

const CORPUS_MINUTES_PER_PAPER = 1.5
const JUDGEMENT_MINUTES = 2
const CLOCK_AFTER_MINUTES = 0.5
const PACE_MIN = 0.5
const PACE_MAX = 3

export const PIPELINE = [
  "ingest",
  "parse",
  "extract",
  "methods",
  "embed",
  "relate",
  "synthesise",
  "limitations",
  "gaps",
  "problems",
  "solutions",
  "hypotheses",
  "experiments",
  "report",
] as const

const CORPUS = new Set<string>(["ingest", "parse", "extract"])

function stageMinutes(name: string, limit: number): number {
  return CORPUS.has(name) ? CORPUS_MINUTES_PER_PAPER * limit : JUDGEMENT_MINUTES
}

export function remainingMinutes(
  limit: number,
  done: readonly string[],
  elapsedMinutes: number | null,
): { low: number; high: number } {
  const finished = new Set(done.filter((name) => PIPELINE.includes(name as (typeof PIPELINE)[number])))
  let spent = 0
  let total = 0
  for (const name of PIPELINE) {
    const minutes = stageMinutes(name, limit)
    total += minutes
    if (finished.has(name)) spent += minutes
  }
  let left = Math.max(total - spent, 0)
  if (
    elapsedMinutes !== null &&
    elapsedMinutes >= CLOCK_AFTER_MINUTES &&
    spent > 0 &&
    total > 0
  ) {
    const weight = Math.min(spent / total, 1)
    const pace = Math.min(PACE_MAX, Math.max(PACE_MIN, elapsedMinutes / spent))
    left = left * ((1 - weight) + weight * pace)
  }
  const low = Math.max(1, Math.round(left * 0.8))
  const high = Math.max(low, Math.round(left * 1.25))
  return { low, high }
}

export function formatSpan(low: number, high: number): string {
  const unit = (minutes: number) => (minutes === 1 ? "1 minute" : `${minutes} minutes`)
  if (low === high) return unit(low)
  return `${low}–${high} minutes`
}

/** The range shown before a run starts. It is the whole plan, not time already spent. */
export function estimateLabel(limit: number): string {
  const { low, high } = remainingMinutes(limit, [], null)
  return `About ${formatSpan(low, high)}`
}

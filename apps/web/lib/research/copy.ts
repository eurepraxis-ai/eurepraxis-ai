export function formatTokens(value: number): string {
  return new Intl.NumberFormat("en-US").format(value)
}

export function statusWord(status: string): string {
  switch (status) {
    case "accepted":
      return "Starting"
    case "running":
      return "Working"
    case "complete":
      return "Finished"
    case "failed":
      return "Stopped"
    case "paused":
      return "Paused"
    case "cancelled":
      return "Cancelled"
    default:
      return "Unknown"
  }
}

export function stageWord(status: string): string {
  switch (status) {
    case "done":
      return "Done"
    case "running":
      return "Working"
    case "failed":
      return "Stopped"
    case "paused":
      return "Paused"
    default:
      return "Waiting"
  }
}

/** UTC, so the server render and the browser agree. */
export function formatClock(iso: string | null): string {
  if (!iso) return ""
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return ""
  const hours = String(date.getUTCHours()).padStart(2, "0")
  const minutes = String(date.getUTCMinutes()).padStart(2, "0")
  return `${hours}:${minutes} UTC`
}

/** A date, UTC, so the server render and the browser agree. */
export function formatDay(iso: string | null | undefined): string {
  if (!iso) return ""
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return ""
  return new Intl.DateTimeFormat("en-GB", {
    day: "numeric",
    month: "long",
    year: "numeric",
    timeZone: "UTC",
  }).format(date)
}

type SubscriptionState = {
  plan: string
  subscription_status?: string | null
  next_billing_date?: string | null
  past_due_ends_at?: string | null
  cancels_at_period_end?: boolean
}

/**
 * What to tell the owner about their subscription.
 *
 * A failed payment is the case worth getting right: the pool is still theirs
 * during the grace period, so the sentence has to say both that something is
 * wrong and that nothing has been taken away yet. Saying only one of those
 * either alarms them for no reason or lets the pool vanish without warning.
 */
export function subscriptionNote(pool: SubscriptionState): string {
  const status = pool.subscription_status ?? ""
  const renews = formatDay(pool.next_billing_date)
  const grace = formatDay(pool.past_due_ends_at)

  switch (status) {
    case "active":
      if (pool.cancels_at_period_end) {
        return renews
          ? `Cancelled. ${pool.plan} runs until ${renews}, then the pool returns to Bench.`
          : `Cancelled. ${pool.plan} runs to the end of this period.`
      }
      return renews ? `Active. Renews on ${renews}.` : "Active."
    case "past_due":
      return grace
        ? `A payment failed. The ${pool.plan} pool stays until ${grace} — update your card before then.`
        : `A payment failed. The ${pool.plan} pool stays for now — update your card.`
    case "on_hold":
      return "On hold after a failed payment. Update your card to restore the pool."
    case "paused":
      return "Paused."
    case "cancelled":
      return "Cancelled."
    case "expired":
      return "Ended."
    case "failed":
      return "The subscription was never set up. Nothing was charged."
    case "":
      return ""
    default:
      return status
  }
}

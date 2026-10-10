/**
 * Which plan a visitor chose, and where choosing it should take them.
 *
 * A plan name arrives in a query string, so it is never trusted: it is matched
 * against this list and anything else becomes null. The API validates again
 * when checkout is called — a name it does not sell is refused there — but a
 * bad name should not survive long enough to reach it, and a null here is what
 * makes the sign-up page fall back to describing the free tier rather than
 * echoing whatever was in the URL.
 */

/** The plans that can be bought. Bench is the free tier and is not one. */
export const PAID_PLANS = ["Reader", "Lab", "Institute"] as const

export type PaidPlan = (typeof PAID_PLANS)[number]

/** The chosen plan, or null if nothing valid was named. */
export function paidPlan(value: string | string[] | undefined | null): PaidPlan | null {
  const name = Array.isArray(value) ? value[0] : value
  if (typeof name !== "string") return null
  const found = PAID_PLANS.find((plan) => plan === name.trim())
  return found ?? null
}

/**
 * Where a pricing card sends someone.
 *
 * A paid plan cannot be bought from a public page: checkout needs a session, a
 * workspace and the owner role, because a pool is bought for a workspace
 * rather than for a person. So the choice is carried through sign-up and
 * finished from inside the workspace.
 */
export function planDestination(plan: string, signedIn: boolean): string {
  const paid = paidPlan(plan)
  if (!paid) return signedIn ? "/home" : "/sign-up"
  return signedIn
    ? `/home/settings?plan=${encodeURIComponent(paid)}`
    : `/sign-up?plan=${encodeURIComponent(paid)}`
}

/** What the card's button says. */
export function planCallToAction(plan: string): string {
  return paidPlan(plan) ? `Choose ${plan}` : "Start a run"
}

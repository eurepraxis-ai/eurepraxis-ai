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

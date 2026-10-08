import Link from "next/link"

export default function MissingInvestigation() {
  return (
    <div className="flex flex-1 flex-col items-center justify-center px-6 pb-16 text-center">
      <h1 className="max-w-md text-[1.75rem] font-semibold tracking-[-0.02em] text-balance">
        That investigation is not in this workspace.
      </h1>
      <Link
        href="/home"
        className="mt-6 text-[15px] font-medium underline decoration-hairline underline-offset-4 hover:decoration-ink focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-ink"
      >
        New investigation
      </Link>
    </div>
  )
}

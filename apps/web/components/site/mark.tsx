import { cn } from "cn"

export function Mark({ className }: { className?: string }) {
  return (
    <span
      aria-hidden
      className={cn(
        "grid size-8 place-items-center rounded-[9px] bg-verdigris text-[13px] font-semibold tracking-tight text-white",
        className,
      )}
    >
      E
    </span>
  )
}

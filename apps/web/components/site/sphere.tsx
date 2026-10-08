import { cn } from "cn"

export function Sphere({ className }: { className?: string }) {
  return (
    <div
      aria-hidden
      className={cn(
        "size-16 rounded-full bg-[radial-gradient(circle_at_32%_28%,#6a6a6a_0%,#2c2c2c_36%,#141414_68%,#0c0c0c_100%)] shadow-[inset_-10px_-12px_20px_rgba(0,0,0,0.45),inset_7px_8px_14px_rgba(255,255,255,0.18)]",
        className,
      )}
    />
  )
}

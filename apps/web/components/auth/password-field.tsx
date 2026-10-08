"use client"

import { useId, useState, type ComponentProps } from "react"
import { AnimatePresence, motion } from "motion/react"
import { Eye, EyeOff } from "lucide-react"
import { Input } from "@/components/ui/input"
import { cn } from "cn"

/** Spring with no bounce: the toggle is a state change, not a flourish. */
const ICON_TRANSITION = { type: "spring", duration: 0.3, bounce: 0 } as const

export function PasswordField({
  className,
  ...props
}: ComponentProps<typeof Input>) {
  const [revealed, setRevealed] = useState(false)
  const [capsLock, setCapsLock] = useState(false)
  const capsId = useId()

  const Icon = revealed ? EyeOff : Eye

  return (
    <div className="relative">
      <Input
        {...props}
        type={revealed ? "text" : "password"}
        aria-describedby={cn(capsLock && capsId, props["aria-describedby"]) || undefined}
        onKeyUp={(event) => setCapsLock(event.getModifierState?.("CapsLock") ?? false)}
        onKeyDown={(event) => setCapsLock(event.getModifierState?.("CapsLock") ?? false)}
        onBlur={(event) => {
          setCapsLock(false)
          props.onBlur?.(event)
        }}
        // Room for the toggle, so a long password never runs under it.
        className={cn("pr-12", className)}
      />

      <button
        type="button"
        // Labelled by state rather than by a generic name: a screen reader
        // user needs to know what pressing it will do.
        aria-label={revealed ? "Hide password" : "Show password"}
        aria-pressed={revealed}
        onClick={() => setRevealed((shown) => !shown)}
        // The icon is 16px; the hit area is the full 44px the control needs.
        className="absolute inset-y-0 right-0 flex w-12 items-center justify-center rounded-r-[12px] text-quiet transition-colors hover:text-ink focus-visible:outline-2 focus-visible:outline-offset-[-2px] focus-visible:outline-ink"
      >
        {/* Both icons share a cell so the swap cross-fades in place. */}
        <span className="relative flex size-4 items-center justify-center">
          <AnimatePresence initial={false} mode="popLayout">
            <motion.span
              key={revealed ? "hide" : "show"}
              initial={{ opacity: 0, scale: 0.25, filter: "blur(4px)" }}
              animate={{ opacity: 1, scale: 1, filter: "blur(0px)" }}
              exit={{ opacity: 0, scale: 0.25, filter: "blur(4px)" }}
              transition={ICON_TRANSITION}
              className="absolute inset-0 flex items-center justify-center"
            >
              {/* 1.5px stroke to match the regular-weight text beside it. */}
              <Icon aria-hidden className="size-4" strokeWidth={1.5} />
            </motion.span>
          </AnimatePresence>
        </span>
      </button>

      <AnimatePresence initial={false}>
        {capsLock ? (
          <motion.p
            id={capsId}
            // Announced, because the cue is otherwise only visual and the
            // person is looking at their keyboard.
            role="status"
            initial={{ opacity: 0, y: -4 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -2 }}
            transition={{ duration: 0.15, ease: [0.2, 0, 0, 1] }}
            className="mt-1.5 text-[13px] leading-5 text-quiet"
          >
            Caps Lock is on.
          </motion.p>
        ) : null}
      </AnimatePresence>
    </div>
  )
}

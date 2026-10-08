"use client"

import { useEffect, useSyncExternalStore } from "react"
import { AnimatePresence, motion } from "motion/react"
import { Moon, Sun } from "lucide-react"

const STORAGE_KEY = "eurepraxis-theme"
const ICON = { type: "spring", duration: 0.3, bounce: 0 } as const

function apply(dark: boolean) {
  document.documentElement.classList.toggle("dark", dark)
  document.documentElement.style.colorScheme = dark ? "dark" : "light"
}

/**
 * The theme lives on <html>, which React does not own: an inline script sets it
 * before the first paint. Reading it with `useSyncExternalStore` rather than
 * copying it into state in an effect means the button always reflects the
 * document, and never renders a value it then has to correct.
 */
function subscribe(onChange: () => void) {
  const observer = new MutationObserver(onChange)
  observer.observe(document.documentElement, {
    attributes: true,
    attributeFilter: ["class"],
  })
  return () => observer.disconnect()
}

const isDark = () => document.documentElement.classList.contains("dark")

// There is no document on the server, and the inline script has not run on the
// first client render either, so both start from light and settle together.
const onServer = () => false

export function ThemeToggle({ className }: { className?: string }) {
  const dark = useSyncExternalStore(subscribe, isDark, onServer)

  useEffect(() => {
    // Someone who never chose follows the system; a stored choice does not.
    // This only touches the document — the observer above reports the change.
    const query = window.matchMedia("(prefers-color-scheme: dark)")
    const follow = () => {
      if (localStorage.getItem(STORAGE_KEY)) return
      apply(query.matches)
    }
    query.addEventListener("change", follow)
    return () => query.removeEventListener("change", follow)
  }, [])

  function toggle() {
    const next = !dark
    apply(next)
    try {
      localStorage.setItem(STORAGE_KEY, next ? "dark" : "light")
    } catch {
      // Private browsing refuses storage; the theme still applies this visit.
    }
  }

  const Icon = dark ? Sun : Moon

  return (
    <button
      type="button"
      onClick={toggle}
      // Named by what pressing it will do, not by the state it is in.
      aria-label={dark ? "Use light theme" : "Use dark theme"}
      className={`grid size-11 place-items-center rounded-full text-ink transition-colors hover:bg-ink/5 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ink ${className ?? ""}`}
    >
      <span className="relative flex size-4 items-center justify-center">
        <AnimatePresence initial={false} mode="popLayout">
          <motion.span
            key={dark ? "sun" : "moon"}
            initial={{ opacity: 0, scale: 0.25, filter: "blur(4px)" }}
            animate={{ opacity: 1, scale: 1, filter: "blur(0px)" }}
            exit={{ opacity: 0, scale: 0.25, filter: "blur(4px)" }}
            transition={ICON}
            className="absolute inset-0 flex items-center justify-center"
          >
            <Icon aria-hidden className="size-4" strokeWidth={1.5} />
          </motion.span>
        </AnimatePresence>
      </span>
    </button>
  )
}

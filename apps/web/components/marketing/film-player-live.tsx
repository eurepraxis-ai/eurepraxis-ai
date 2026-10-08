"use client"

import { useEffect, useRef } from "react"
import { cn } from "cn"
import { MediaPlayer, MediaProvider, type MediaPlayerInstance } from "@vidstack/react"
import {
  DefaultVideoLayout,
  defaultLayoutIcons,
} from "@vidstack/react/player/layouts/default"
import type { FilmPlayerProps } from "@/components/marketing/film-player"
import "@vidstack/react/player/styles/default/theme.css"
import "@vidstack/react/player/styles/default/layouts/video.css"

function safePlay(player: MediaPlayerInstance) {
  try {
    void player.play().catch(() => {})
  } catch {
    /* The provider is not ready yet. can-play retries. */
  }
}

function safePause(player: MediaPlayerInstance) {
  try {
    void player.pause().catch(() => {})
  } catch {
    /* Ignore a pause that arrives before the provider exists. */
  }
}

export function LiveFilmPlayer({
  src,
  poster,
  title,
  muted = false,
  loop = false,
  autoPlay = false,
  load = "visible",
  tone = "ink",
}: FilmPlayerProps) {
  const host = useRef<HTMLDivElement>(null)
  const player = useRef<MediaPlayerInstance>(null)
  const wantPlay = useRef(false)
  const started = useRef(false)
  const frame = cn(
    "w-full overflow-hidden rounded-[24px] bg-band ring-1",
    tone === "ink" ? "ring-white/15" : "ring-ink/10",
    "[&_.vds-chapter-title]:sr-only",
  )

  useEffect(() => {
    const el = host.current
    if (!el) return
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches
    let visible = false

    const sync = () => {
      const media = player.current
      if (!media) return
      const playNow =
        autoPlay && !reduce && visible && document.visibilityState === "visible"
      wantPlay.current = playNow
      if (playNow) {
        started.current = true
        safePlay(media)
        return
      }
      if (started.current && (!visible || document.visibilityState === "hidden")) {
        safePause(media)
      }
    }

    const observer = new IntersectionObserver(
      ([entry]) => {
        visible = entry?.isIntersecting ?? false
        sync()
      },
      { threshold: 0.25 },
    )
    observer.observe(el)
    document.addEventListener("visibilitychange", sync)
    return () => {
      observer.disconnect()
      document.removeEventListener("visibilitychange", sync)
    }
  }, [autoPlay])

  return (
    <div ref={host} className="w-full">
      <MediaPlayer
        ref={player}
        src={src}
        poster={poster}
        title={title}
        aspectRatio="16/9"
        playsInline
        muted={muted}
        loop={loop}
        load={load}
        posterLoad="eager"
        storage={null}
        keyTarget="player"
        className={frame}
        style={{
          "--media-brand": "#f3f3f3",
          "--media-controls-color": "#f7f7f7",
          "--media-focus-ring-color": "#f3f3f3",
        }}
        onCanPlay={() => {
          const media = player.current
          if (media && wantPlay.current) safePlay(media)
        }}
        onPlay={() => {
          started.current = true
        }}
      >
        <MediaProvider />
        <DefaultVideoLayout icons={defaultLayoutIcons} colorScheme="dark" />
      </MediaPlayer>
    </div>
  )
}

"use client"

import dynamic from "next/dynamic"

export type FilmPlayerProps = {
  src: string
  poster: string
  title: string
  muted?: boolean
  loop?: boolean
  autoPlay?: boolean
  load?: "visible" | "play"
  tone?: "ink" | "paper"
}

function FilmFrame() {
  return <div className="aspect-video w-full rounded-[24px] bg-band ring-1 ring-white/10" />
}

const LiveFilmPlayer = dynamic<FilmPlayerProps>(
  () => import("@/components/marketing/film-player-live").then((mod) => mod.LiveFilmPlayer),
  { ssr: false, loading: FilmFrame },
)

export function FilmPlayer(props: FilmPlayerProps) {
  return <LiveFilmPlayer {...props} />
}

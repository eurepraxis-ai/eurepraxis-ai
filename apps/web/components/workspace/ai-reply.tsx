"use client"

import { useEffect, type RefObject } from "react"
import TextType from "@/components/TextType"

export function AiReply({ text }: { text: string }) {
  return (
    <TextType
      as="span"
      text={text}
      loop={false}
      typingSpeed={18}
      initialDelay={40}
      showCursor
      cursorCharacter="|"
      className="whitespace-pre-wrap"
    />
  )
}

export function useStickToBottom(ref: RefObject<HTMLElement | null>, token: string | number) {
  useEffect(() => {
    const node = ref.current
    if (!node) return
    const follow = () => {
      const gap = node.scrollHeight - node.scrollTop - node.clientHeight
      if (gap < 80) node.scrollTop = node.scrollHeight
    }
    const observer = new ResizeObserver(follow)
    for (const child of node.children) observer.observe(child)
    return () => observer.disconnect()
  }, [ref, token])
}

import type { Metadata } from "next"
import { Chain } from "@/components/marketing/chain"
import { Closing } from "@/components/marketing/closing"
import { Faq } from "@/components/marketing/faq"
import { FeatureBento } from "@/components/marketing/feature-bento"
import { Hero } from "@/components/marketing/hero"
import { Pricing } from "@/components/marketing/pricing"
import { Roadmap } from "@/components/marketing/roadmap"
import { Showcase } from "@/components/marketing/showcase"
import { Walkthrough } from "@/components/marketing/walkthrough"

export const metadata: Metadata = {
  title: { absolute: "Eurepraxis" },
  description:
    "Eurepraxis keeps the path from a paper passage to a research gap, so a proposed problem can be explained.",
}

export default function HomePage() {
  return (
    <>
      <Hero />
      {/* The working chain comes first: it is the claim the rest of the page
          rests on, and it is the part that already runs. */}
      <Chain />
      <FeatureBento />
      <Showcase />
      <Walkthrough />
      <Pricing />
      {/* Before the FAQ and the closing ask, so what is missing is read while
          the reader is still deciding rather than after. */}
      <Roadmap />
      <Faq />
      <Closing />
    </>
  )
}

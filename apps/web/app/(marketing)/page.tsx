import type { Metadata } from "next"
import { Closing } from "@/components/marketing/closing"
import { Faq } from "@/components/marketing/faq"
import { FeatureBento } from "@/components/marketing/feature-bento"
import { Hero } from "@/components/marketing/hero"
import { Pricing } from "@/components/marketing/pricing"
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
      <FeatureBento />
      <Showcase />
      <Walkthrough />
      <Pricing />
      <Faq />
      <Closing />
    </>
  )
}

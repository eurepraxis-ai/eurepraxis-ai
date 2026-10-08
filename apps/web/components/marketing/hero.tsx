import { HeroField } from "@/components/marketing/hero-field"
import { HeroStage } from "@/components/marketing/hero-stage"
import { Section } from "@/components/site/section"

export function Hero() {
  return (
    <Section
      tone="white"
      padding="hero"
      backdrop={<HeroField />}
    >
      <HeroStage />
    </Section>
  )
}

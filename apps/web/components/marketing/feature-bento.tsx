import { MethodBot } from "@/components/marketing/method-bot"
import { Eyebrow, Section, SectionTitle } from "@/components/site/section"
import { numpyRecord, sampleRun } from "@/lib/content/site"

export function FeatureBento() {
  return (
    <Section id="method" tone="paper">
      <Eyebrow>Method</Eyebrow>
      <SectionTitle>It tells you where it stopped.</SectionTitle>
      <p className="mt-4 max-w-[38rem] text-[17px] leading-[1.5] text-pretty text-quiet">
        Ingest, parse and extract finished. Embedding stopped partway, so relate never
        started. Nothing fills that gap in: the run is readable up to the point it
        reached, and silent after it.
      </p>

      <div className="mt-10 overflow-hidden rounded-[24px] bg-band shadow-[0_16px_40px_rgba(20,20,20,0.08)] ring-1 ring-ink-line">
        <MethodBot />
      </div>

      <p className="mt-4 max-w-[46rem] text-[15px] leading-[1.6] text-pretty text-quiet">
        Run {sampleRun.id}, as it was recorded. {sampleRun.papers} papers were ingested and
        parsed for{" "}
        <span className="font-mono text-[13px] text-ink">{sampleRun.query}</span>, and their
        claims extracted. Passage 182 keeps its claim. {numpyRecord.title} is a separate
        resolved record, {numpyRecord.venue}, doi:{numpyRecord.doi}, PMID {numpyRecord.pmid}.
      </p>
    </Section>
  )
}

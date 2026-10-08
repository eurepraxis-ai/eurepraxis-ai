import { EvidenceBench } from "@/components/marketing/evidence-bench"
import { Eyebrow, Section, SectionTitle } from "@/components/site/section"
import { numpyRecord, sampleRun } from "@/lib/content/site"

export function FeatureBento() {
  return (
    <Section id="method" tone="paper">
      <Eyebrow>Method</Eyebrow>
      <SectionTitle>A claim you can walk back.</SectionTitle>
      <p className="mt-4 max-w-[36rem] text-[17px] leading-[1.5] text-pretty text-quiet">
        Ingest and parse finished. Extract stopped on quota. The run is still readable.
      </p>
      <div className="mt-10 overflow-hidden rounded-[24px] bg-ink shadow-[0_16px_40px_rgba(20,20,20,0.08)] ring-1 ring-ink-line">
        <EvidenceBench />
      </div>
      <p className="mt-4 max-w-[46rem] text-[15px] leading-[1.6] text-pretty text-quiet">
        Illustrated run {sampleRun.id}. Nothing is sent. {sampleRun.papers} papers were ingested and parsed for{" "}
        <span className="font-mono text-[13px] text-ink">{sampleRun.query}</span>. Extract stopped when the quota ran
        out, so relate did not start. Passage 182 keeps its claim. {numpyRecord.title} is a separate resolved record,{" "}
        {numpyRecord.venue}, doi:{numpyRecord.doi}, PMID {numpyRecord.pmid}.
      </p>
    </Section>
  )
}

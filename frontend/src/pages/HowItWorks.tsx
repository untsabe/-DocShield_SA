import { ScanLine } from 'lucide-react'
import { useEffect } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { VerdictBadge } from '../components/Verdict'

const LAYERS = [
  {
    title: 'Image quality checks',
    text: 'Resolution, focus, lighting and glare are measured first. Poor photos limit every other check, so they are flagged clearly.',
  },
  {
    title: 'Text recognition (Tesseract OCR)',
    text: 'Text is extracted from the image on our server using the open-source Tesseract engine. No generative AI is involved.',
  },
  {
    title: 'Document-specific validation',
    text: 'Each document type has its own rules. SA IDs are checked for a valid structure, date of birth, gender and citizenship codes, and Luhn checksum, and printed details are compared with the ID number. Payslips are checked for totals that reconcile, plausible UIF and a sensible pay date. Proof of address is checked for a recognised issuer, a readable address and a recent date.',
  },
  {
    title: 'Image forensics',
    text: 'Error level analysis (ELA) highlights regions that recompress differently from the rest of the image, which can indicate editing. Metadata is checked for image-editing software. These are supporting evidence only.',
  },
  {
    title: 'Hidden text and manipulation screening',
    text: 'PDFs and Word files are checked for text nobody would see: white-on-white, invisible, microscopic, covered, off-page or hidden-formatted text, and comments. Photos get a contrast-boosted pass for faint text. Hidden text and the visible text are then checked by injection rules and scored by Meta’s Prompt Guard 2 classifier, running locally. Anything found is revealed and highlighted on the page. It never influences the other checks.',
  },
  {
    title: 'Deterministic scoring',
    text: 'Each issue adds a fixed number of risk points. Critical validation failures, such as an invalid ID checksum, always produce Red. The same document always gets the same result.',
  },
]

export default function HowItWorks() {
  const { hash } = useLocation()
  useEffect(() => {
    if (hash) document.querySelector(hash)?.scrollIntoView()
  }, [hash])

  return (
    <div className="container-page max-w-4xl py-10 sm:py-14">
      <p className="eyebrow">How It Works</p>
      <h1 className="mt-3 text-3xl font-extrabold tracking-tight sm:text-4xl">Explainable checks, not a black box</h1>
      <p className="mt-4 text-lg text-ink-soft">
        DocShield SA combines text recognition, South African validation rules and image forensics to give you a
        clear, repeatable document risk assessment.
      </p>

      <ol className="mt-10 space-y-4">
        {LAYERS.map((l, i) => (
          <li key={l.title} className="card flex gap-4 p-5">
            <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-brand-600 text-sm font-bold text-white">
              {i + 1}
            </span>
            <div>
              <h2 className="font-bold">{l.title}</h2>
              <p className="mt-1 text-sm leading-relaxed text-ink-soft">{l.text}</p>
            </div>
          </li>
        ))}
      </ol>

      <h2 className="mt-14 text-2xl font-bold">Reading your result</h2>
      <div className="mt-6 grid gap-4 sm:grid-cols-3">
        {[
          { v: 'GREEN' as const, t: 'Low risk', d: 'No significant issues found. Continue with your normal verification process.' },
          { v: 'AMBER' as const, t: 'Needs review', d: 'Inconsistencies, possible editing or poor image quality. Review the original document.' },
          { v: 'RED' as const, t: 'High risk', d: 'Critical validation failures or several serious issues. Do not rely on the document without independent verification.' },
        ].map(({ v, t, d }) => (
          <div key={v} className="card p-5">
            <VerdictBadge verdict={v} />
            <h3 className="mt-3 font-bold">{t}</h3>
            <p className="mt-1 text-sm text-ink-soft">{d}</p>
          </div>
        ))}
      </div>

      <section id="limits" className="mt-14 scroll-mt-24 rounded-2xl border border-amber-100 bg-amber-50 p-6">
        <h2 className="text-xl font-bold">What DocShield SA cannot do</h2>
        <ul className="mt-3 list-disc space-y-2 pl-5 text-sm text-ink-soft">
          <li>It does not authenticate identities or confirm that a person is who they claim to be.</li>
          <li>It cannot conclusively determine whether a document is forged. A Green result is not proof of authenticity.</li>
          <li>It does not connect to the Department of Home Affairs, employers, banks or utilities.</li>
          <li>Forwarded or heavily compressed photos (e.g. via messaging apps) reduce the reliability of image forensics.</li>
          <li>OCR can misread text in poor photos. Check flagged details against the original document.</li>
          <li>Optional AI explanations describe the findings in plain language. They can be wrong, and they never change the Green, Amber or Red result.</li>
        </ul>
      </section>

      <div className="mt-10 text-center">
        <Link to="/scan" className="btn-primary px-6 text-base">
          <ScanLine className="h-5 w-5" aria-hidden="true" /> Scan a Document
        </Link>
      </div>
    </div>
  )
}

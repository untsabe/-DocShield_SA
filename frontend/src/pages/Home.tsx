import {
  ArrowRight, BadgeCheck, Briefcase, Building2, Eye, FileSearch, IdCard, KeyRound, Lock, Receipt,
  ScanLine, ShieldCheck, House, Upload, UserCheck, Zap,
} from 'lucide-react'
import { Link } from 'react-router-dom'
import { VerdictBadge } from '../components/Verdict'

const AUDIENCES = [
  {
    icon: Briefcase,
    title: 'Business Owners',
    text: 'Screen the ID documents and supporting paperwork that new employees, applicants or business contacts submit, before you rely on them for onboarding or credit decisions.',
    example: 'An SMME checks a new hire’s ID and proof of address before adding them to payroll.',
  },
  {
    icon: Building2,
    title: 'Real Estate Agencies',
    text: 'Run a consistent first check on application packs — IDs, payslips and proof of address — and flag the files that need independent verification before they reach approval.',
    example: 'An agent spots a payslip whose totals don’t add up before submitting an application.',
  },
  {
    icon: KeyRound,
    title: 'Individual Landlords',
    text: 'Check documents received over WhatsApp or email for readability, valid ID numbers and signs of editing, without paying for enterprise screening software.',
    example: 'A landlord sees that a printed date of birth doesn’t match the ID number.',
  },
]

const FEATURES = [
  { icon: Zap, title: 'Results in seconds', text: 'Upload a photo and get a clear Green, Amber or Red assessment straight away.' },
  { icon: Eye, title: 'Explainable', text: 'Every result lists the exact checks that passed or failed, in plain language.' },
  { icon: Lock, title: 'Privacy first', text: 'Documents are processed in memory and never stored. No account required.' },
]

const DOCS = [
  { icon: IdCard, title: 'South African ID', checks: ['13-digit structure and checksum', 'Date of birth and gender codes', 'Printed details vs ID number'] },
  { icon: Receipt, title: 'Payslips', checks: ['Gross, deductions and net pay reconcile', 'UIF contribution consistency', 'Pay date plausibility'] },
  { icon: House, title: 'Proof of address', checks: ['Recognised issuer type', 'Readable street, town and postal code', 'Issued within three months'] },
]

export default function Home() {
  return (
    <>
      {/* Hero */}
      <section className="relative overflow-hidden bg-gradient-to-b from-brand-50/70 via-white to-white">
        <div className="container-page grid items-center gap-12 py-14 sm:py-20 lg:grid-cols-[1.1fr_1fr]">
          <div>
            <p className="eyebrow">Document fraud screening for South Africa</p>
            <h1 className="mt-4 text-4xl font-extrabold leading-[1.1] tracking-tight sm:text-5xl">
              Detect Document Risks Before They Become{' '}
              <span className="text-brand-600">Business Problems.</span>
            </h1>
            <p className="mt-5 max-w-xl text-lg text-ink-soft">
              Screen South African IDs, payslips and proof-of-address documents for potential inconsistencies and signs
              of tampering — quickly, securely and with clear explanations.
            </p>
            <div className="mt-8 flex flex-col gap-3 sm:flex-row">
              <Link to="/scan" className="btn-primary px-6 text-base">
                <ScanLine className="h-5 w-5" aria-hidden="true" /> Scan a Document
              </Link>
              <Link to="/how-it-works" className="btn-secondary px-6 text-base">
                Explore How It Works <ArrowRight className="h-4 w-4" aria-hidden="true" />
              </Link>
            </div>
            <ul className="mt-8 flex flex-wrap gap-x-6 gap-y-2 text-sm text-ink-soft">
              {['No account needed', 'Nothing stored', 'POPIA-conscious'].map((t) => (
                <li key={t} className="flex items-center gap-1.5">
                  <BadgeCheck className="h-4 w-4 text-safe-600" aria-hidden="true" /> {t}
                </li>
              ))}
            </ul>
          </div>

          {/* Product preview */}
          <div className="card relative p-5 sm:p-6" aria-hidden="true">
            <div className="flex items-center justify-between rounded-xl border border-amber-100 bg-amber-50 p-4">
              <div>
                <p className="text-[11px] font-semibold uppercase tracking-wider text-amber-700">Document Risk Assessment</p>
                <p className="mt-1 text-xl font-bold">Needs review</p>
              </div>
              <VerdictBadge verdict="AMBER" />
            </div>
            <ul className="mt-4 divide-y divide-slate-100 text-sm">
              {[
                ['pass', 'SA ID number format is valid'],
                ['pass', 'ID checksum passed'],
                ['warn', 'Printed date of birth differs from ID number'],
                ['warn', 'Minor compression differences found'],
                ['pass', 'Nationality details found'],
              ].map(([s, t]) => (
                <li key={t} className="flex items-center gap-3 py-2.5">
                  <span className={`h-2.5 w-2.5 rounded-full ${s === 'pass' ? 'bg-safe-600' : 'bg-amber-500'}`} />
                  {t}
                </li>
              ))}
            </ul>
            <div className="mt-4 rounded-xl bg-brand-50 p-4 text-sm">
              <p className="font-semibold text-brand-700">Review the original document</p>
              <p className="mt-1 text-ink-soft">Inspect the original before relying on it.</p>
            </div>
          </div>
        </div>
      </section>

      {/* Features */}
      <section className="container-page py-10">
        <div className="grid gap-4 sm:grid-cols-3">
          {FEATURES.map(({ icon: Icon, title, text }) => (
            <div key={title} className="flex gap-4 rounded-2xl p-4">
              <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-brand-50 text-brand-600">
                <Icon className="h-5 w-5" aria-hidden="true" />
              </div>
              <div>
                <h3 className="font-semibold">{title}</h3>
                <p className="mt-1 text-sm text-ink-muted">{text}</p>
              </div>
            </div>
          ))}
        </div>
      </section>

      {/* Audiences */}
      <section className="bg-slate-50/70 py-16 sm:py-20">
        <div className="container-page">
          <div className="max-w-2xl">
            <p className="eyebrow">Who it’s for</p>
            <h2 className="mt-3 text-3xl font-bold tracking-tight sm:text-4xl">
              Built for the People Who Handle Important Documents.
            </h2>
            <p className="mt-4 text-ink-soft">
              Whether you onboard staff, process applications or manage a single property, DocShield SA gives you a
              consistent first check before you make a decision.
            </p>
          </div>
          <div className="mt-10 grid gap-6 md:grid-cols-3">
            {AUDIENCES.map(({ icon: Icon, title, text, example }) => (
              <article key={title} className="card flex flex-col p-6">
                <div className="flex h-12 w-12 items-center justify-center rounded-xl bg-brand-600 text-white">
                  <Icon className="h-6 w-6" aria-hidden="true" />
                </div>
                <h3 className="mt-5 text-lg font-bold">{title}</h3>
                <p className="mt-2 flex-1 text-sm leading-relaxed text-ink-soft">{text}</p>
                <p className="mt-5 rounded-xl bg-brand-50 p-3 text-sm text-brand-900">
                  <span className="font-semibold">For example: </span>
                  {example}
                </p>
              </article>
            ))}
          </div>
          <p className="mt-6 flex items-start gap-2 text-sm text-ink-muted">
            <UserCheck className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
            HR teams and other professionals can also use DocShield SA for preliminary screening where they are
            authorised to process the document.
          </p>
        </div>
      </section>

      {/* Supported documents */}
      <section className="container-page py-16 sm:py-20">
        <p className="eyebrow">Supported documents</p>
        <h2 className="mt-3 text-3xl font-bold tracking-tight">Separate checks for each document type</h2>
        <p className="mt-3 max-w-2xl text-ink-soft">
          Each document is checked against rules that apply to it. Payslips and proof of address are never forced
          through ID number validation.
        </p>
        <div className="mt-10 grid gap-6 md:grid-cols-3">
          {DOCS.map(({ icon: Icon, title, checks }) => (
            <div key={title} className="card p-6">
              <Icon className="h-7 w-7 text-brand-600" aria-hidden="true" />
              <h3 className="mt-4 font-bold">{title}</h3>
              <ul className="mt-3 space-y-2 text-sm text-ink-soft">
                {checks.map((c) => (
                  <li key={c} className="flex gap-2">
                    <BadgeCheck className="mt-0.5 h-4 w-4 shrink-0 text-safe-600" aria-hidden="true" /> {c}
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </div>
      </section>

      {/* Steps */}
      <section className="bg-slate-50/70 py-16">
        <div className="container-page">
          <h2 className="text-center text-3xl font-bold tracking-tight">Three steps to a clearer decision</h2>
          <ol className="mt-10 grid gap-6 md:grid-cols-3">
            {[
              { icon: Upload, title: 'Upload a document', text: 'Choose the document type and upload a clear photo or scan.' },
              { icon: FileSearch, title: 'Automated analysis', text: 'OCR, validation rules and image forensics run in seconds.' },
              { icon: ShieldCheck, title: 'Clear assessment', text: 'Get a Green, Amber or Red result with reasons and next steps.' },
            ].map(({ icon: Icon, title, text }, i) => (
              <li key={title} className="card p-6 text-center">
                <span className="mx-auto flex h-12 w-12 items-center justify-center rounded-full bg-brand-600 text-white">
                  <Icon className="h-5 w-5" aria-hidden="true" />
                </span>
                <p className="mt-4 text-xs font-semibold text-brand-600">STEP {i + 1}</p>
                <h3 className="mt-1 font-bold">{title}</h3>
                <p className="mt-2 text-sm text-ink-muted">{text}</p>
              </li>
            ))}
          </ol>
        </div>
      </section>

      {/* CTA */}
      <section className="container-page py-16">
        <div className="rounded-3xl bg-brand-600 px-6 py-12 text-center text-white sm:px-12">
          <h2 className="text-3xl font-bold tracking-tight">Check your next document in seconds</h2>
          <p className="mx-auto mt-3 max-w-xl text-brand-100">
            No sign-up. No storage. Just a clear, explainable risk assessment.
          </p>
          <Link to="/scan" className="btn mt-8 bg-white px-6 text-base text-brand-700 hover:bg-brand-50">
            <ScanLine className="h-5 w-5" aria-hidden="true" /> Scan a Document
          </Link>
        </div>
      </section>
    </>
  )
}

import { Cpu, EyeOff, FileX, Lock, ShieldCheck, Sparkles, UserCheck } from 'lucide-react'

const POINTS = [
  { icon: FileX, title: 'No document storage', text: 'Uploaded images are processed in server memory and discarded as soon as the result is returned. Nothing is written to disk or a database.' },
  { icon: EyeOff, title: 'Minimal data returned', text: 'Results mask the middle digits of ID numbers. Extracted text is never sent back to your browser or logged.' },
  { icon: UserCheck, title: 'No account required', text: 'You don’t need to sign up or tell us your industry to scan a document.' },
  { icon: Lock, title: 'Local history only', text: 'My Scans keeps a short summary (document type, result and date) in your browser only. You can clear it at any time.' },
  { icon: Cpu, title: 'No generative AI in decisions', text: 'Results come from deterministic OCR, validation rules and image analysis. Instructions hidden in a document (prompt injection) cannot change the outcome, and are flagged as a warning sign.' },
  { icon: Sparkles, title: 'Optional AI explanations', text: 'If you choose “Explain this result”, only the findings list is sent to Anthropic’s Claude, with every number removed. The image and document text are never sent, and the AI cannot change the result.' },
  { icon: ShieldCheck, title: 'Secure uploads', text: 'Files are identified by their content, size- and page-limited, and checked before analysis. Password-protected PDFs and macro-enabled Word files are refused. Requests are rate-limited.' },
]

export default function Privacy() {
  return (
    <div className="container-page max-w-4xl py-10 sm:py-14">
      <p className="eyebrow">Privacy &amp; POPIA</p>
      <h1 className="mt-3 text-3xl font-extrabold tracking-tight sm:text-4xl">How we protect personal information</h1>
      <p className="mt-4 text-lg text-ink-soft">
        Identity documents, payslips and statements contain sensitive personal information. DocShield SA is designed
        to process as little of it as possible, for as short a time as possible.
      </p>
      <div className="mt-10 grid gap-4 sm:grid-cols-2">
        {POINTS.map(({ icon: Icon, title, text }) => (
          <div key={title} className="card p-5">
            <Icon className="h-6 w-6 text-brand-600" aria-hidden="true" />
            <h2 className="mt-3 font-bold">{title}</h2>
            <p className="mt-1 text-sm text-ink-soft">{text}</p>
          </div>
        ))}
      </div>
      <section className="mt-10 rounded-2xl bg-slate-50 p-6 text-sm text-ink-soft">
        <h2 className="text-base font-bold text-ink">Your responsibilities</h2>
        <p className="mt-2">
          Under the Protection of Personal Information Act (POPIA), you should only scan documents you are authorised
          to process, for a legitimate purpose such as application screening or onboarding. Let the document owner know
          that their document will be checked, and keep any copies you hold secure.
        </p>
      </section>
    </div>
  )
}

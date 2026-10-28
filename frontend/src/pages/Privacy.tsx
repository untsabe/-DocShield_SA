import { Cpu, EyeOff, FileX, Link2, Lock, ShieldCheck, Sparkles, UserCheck } from 'lucide-react'

const POINTS = [
  { icon: FileX, title: 'No document storage', text: 'Uploaded files are processed in server memory and discarded as soon as the result is returned. Nothing is written to disk or a database, and no person ever views them.' },
  { icon: Link2, title: 'Only links are shared', text: 'When live threat intelligence is switched on, link addresses (without query strings, which can hold personal data) are looked up with Google Safe Browsing, URLhaus or VirusTotal. Document text is never sent. VirusTotal shares lookups with its security community.' },
  { icon: UserCheck, title: 'No account required', text: 'You don’t need to sign up or tell us anything about your business to scan a document.' },
  { icon: Lock, title: 'Local history only', text: 'My Scans keeps a short summary (document type, result and date) in your browser only. You can clear it at any time.' },
  { icon: Cpu, title: 'No generative AI in decisions', text: 'Results come from deterministic rules, a local classifier and threat-intelligence lookups. Instructions hidden in a document (prompt injection) cannot change the outcome, and are flagged as a warning sign.' },
  { icon: Sparkles, title: 'Optional AI explanations', text: 'If you choose “Explain this result”, only the findings list is sent to Anthropic’s Claude, with every number removed. The document and its text are never sent, and the AI cannot change the result.' },
  { icon: ShieldCheck, title: 'Secure uploads', text: 'Files are identified by their content, size- and page-limited, and parsed without ever being opened or run. Programs disguised as documents and password-protected PDFs are refused. Requests are rate-limited.' },
  { icon: EyeOff, title: 'Minimal data returned', text: 'Results mask the middle digits of ID numbers, and link addresses are shown as text that can’t be clicked by accident.' },
]

export default function Privacy() {
  return (
    <div className="container-page max-w-4xl py-10 sm:py-14">
      <p className="eyebrow">Privacy &amp; POPIA</p>
      <h1 className="mt-3 text-3xl font-semibold tracking-tight sm:text-4xl">How we protect personal information</h1>
      <p className="mt-4 text-lg text-ink-soft">
        Invoices, contracts and supplier letters contain confidential business and personal information. DocShield SA
        is designed to process as little of it as possible, for as short a time as possible.
      </p>
      <div className="mt-10 grid gap-4 sm:grid-cols-2">
        {POINTS.map(({ icon: Icon, title, text }) => (
          <div key={title} className="card p-5">
            <Icon className="h-6 w-6 text-brand-600" aria-hidden="true" />
            <h2 className="mt-3 font-semibold">{title}</h2>
            <p className="mt-1 text-sm text-ink-soft">{text}</p>
          </div>
        ))}
      </div>
      <section className="mt-10 rounded-2xl bg-paper-50 p-6 text-sm text-ink-soft">
        <h2 className="text-base font-semibold text-ink">Your responsibilities</h2>
        <p className="mt-2">
          Under the Protection of Personal Information Act (POPIA), you should only scan documents you are authorised
          to process, for a legitimate purpose such as checking a document before paying or signing. Where a document
          contains someone else’s personal information, keep any copies you hold secure.
        </p>
      </section>
    </div>
  )
}

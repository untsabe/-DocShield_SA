import { ScanLine } from 'lucide-react'
import { useEffect } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { VerdictBadge } from '../components/Verdict'

const LAYERS = [
  {
    title: 'Safe file intake',
    text: 'Files are identified by their content, never their name, and are parsed rather than opened, so nothing in them can run. Programs disguised as documents are refused. Word macros, remote templates, embedded objects, PDF JavaScript and hidden PDF attachments are reported as dangerous.',
  },
  {
    title: 'Text extraction',
    text: 'PDFs are read with PyMuPDF and Word files with python-docx, including each piece of text’s colour, size and position. Photos and scans are read with the open-source Tesseract OCR engine.',
  },
  {
    title: 'Link checks',
    text: 'Every link is checked offline for phishing tricks: lookalike bank, SARS and payment-provider addresses, link text that hides the real destination, look-alike characters, raw IP addresses, shorteners, free website builders and program downloads. When free API keys are configured, links are also looked up in Google Safe Browsing, URLhaus and VirusTotal. Only the link address is sent, without its query string.',
  },
  {
    title: 'Payment-fraud red flags',
    text: 'Business documents are checked for the signs of invoice fraud and Business Email Compromise: requests to pay into new bank details, urgency and threats, “don’t call us” instructions, crypto or gift-card payments, lookalike email domains, branch codes that belong to a different bank, invalid VAT numbers and invoice totals or VAT that don’t add up.',
  },
  {
    title: 'Hidden text and prompt injection',
    text: 'Text nobody would see (white-on-white, invisible, microscopic, covered, off-page, hidden-formatted text and comments) is found and revealed. Hidden and visible text are checked by prompt-injection rules and scored by Meta’s Prompt Guard 2 classifier, running locally. Anything found is highlighted on the page.',
  },
  {
    title: 'Personal documents',
    text: 'IDs, payslips, bank statements and proof of address get their own checks: SA ID number structure and checksum, payslip and statement arithmetic, branch codes, dates, and error level analysis for edited photos.',
  },
  {
    title: 'Deterministic scoring',
    text: 'Each issue adds a fixed number of risk points. Critical findings, such as a link on a threat-intelligence list or a document with macros, always produce Red. The same document always gets the same result, and no AI is involved in the decision.',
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
      <h1 className="mt-3 text-3xl font-semibold tracking-tight sm:text-4xl">Explainable checks, not a black box</h1>
      <p className="mt-4 text-lg text-ink-soft">
        DocShield SA combines safe file parsing, link checks, payment-fraud rules and prompt-injection detection to
        give you a clear, repeatable risk assessment before you click or pay.
      </p>

      <ol className="mt-10 border-t border-ink/15">
        {LAYERS.map((l, i) => (
          <li key={l.title} className="grid gap-2 border-b border-ink/15 py-6 sm:grid-cols-[4rem_1fr] sm:gap-6">
            <span className="font-display text-3xl font-medium leading-none text-brand-600">
              {String(i + 1).padStart(2, '0')}
            </span>
            <div>
              <h2 className="text-xl font-semibold">{l.title}</h2>
              <p className="mt-2 leading-relaxed text-ink-soft">{l.text}</p>
            </div>
          </li>
        ))}
      </ol>

      <h2 className="mt-14 text-2xl font-semibold">Reading your result</h2>
      <div className="mt-6 grid gap-4 sm:grid-cols-3">
        {[
          { v: 'GREEN' as const, t: 'Low risk', d: 'No significant issues found. Still confirm new bank details by phone before paying.' },
          { v: 'AMBER' as const, t: 'Needs review', d: 'Warning signs such as changed bank details or a suspicious link. Check with the sender before you act.' },
          { v: 'RED' as const, t: 'High risk', d: 'Strong signs of fraud, phishing or malware. Do not click, open or pay until it has been verified.' },
        ].map(({ v, t, d }) => (
          <div key={v} className="card p-5">
            <VerdictBadge verdict={v} />
            <h3 className="mt-3 font-bold">{t}</h3>
            <p className="mt-1 text-sm text-ink-soft">{d}</p>
          </div>
        ))}
      </div>

      <section id="limits" className="mt-14 scroll-mt-24 rounded-2xl border border-amber-100 bg-amber-50 p-6">
        <h2 className="text-xl font-semibold">What DocShield SA cannot do</h2>
        <ul className="mt-3 list-disc space-y-2 pl-5 text-sm text-ink-soft">
          <li>It cannot prove a document is safe or genuine. A Green result is not a guarantee.</li>
          <li>Brand-new phishing sites may not be on any threat-intelligence list yet, and offline checks only know the brands they were built for.</li>
          <li>It does not contact your supplier or bank. Always confirm bank details by phone, using a number you already have.</li>
          <li>It does not review whether contract terms are fair. Read important agreements yourself or ask an attorney.</li>
          <li>Links and hidden text can only be checked in the original file; photos and screenshots show visible text only.</li>
          <li>It does not connect to the Department of Home Affairs (the identity check in this prototype runs in demo mode).</li>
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

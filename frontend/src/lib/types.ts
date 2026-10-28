export type DocumentType =
  | 'invoice' | 'supplier_letter' | 'contract' | 'other'
  | 'sa_id' | 'payslip' | 'bank_statement' | 'proof_of_address'
export type Verdict = 'GREEN' | 'AMBER' | 'RED'
export type FindingStatus = 'pass' | 'warn' | 'fail' | 'info'

export interface Finding {
  id: string
  title: string
  detail: string
  status: FindingStatus
  category: 'validation' | 'consistency' | 'forensics' | 'quality' | 'content' | 'security'
  points: number
  critical: boolean
}

export interface AnalysisResult {
  scan_id: string
  document_type: DocumentType
  document_label: string
  detection: { auto: boolean; confidence: 'high' | 'medium' | 'user'; suggestions: DocumentType[] }
  verdict: Verdict
  risk_score: number
  headline: string
  summary: string
  findings: Finding[]
  recommendation: { title: string; text: string; steps: string[] }
  file_type: 'image' | 'pdf' | 'docx'
  quality: { width: number; height: number; sharpness: number; brightness: number; glare_ratio: number } | null
  ela: {
    available: boolean
    image: string | null
    anomaly_ratio: number | null
    level: 'low' | 'moderate' | 'high' | 'not_applicable'
    note: string
  }
  ocr: { available: boolean; engine: string; confidence: number | null; characters: number }
  hidden_text: HiddenText[]
  pages: { page: number; image: string }[]
  prompt_guard: { available: boolean; model: string; status: string; segments_scored: number; max_score: number | null }
  injection: {
    detected: boolean
    techniques: string[]
    items: {
      text: string
      source: 'hidden' | 'visible'
      location: string
      page: number | null
      reasons: string[]
      techniques: string[]
      prompt_guard: number | null
    }[]
  }
  links: LinkCheck[]
  threat_intel: { providers: string[]; status: string; links_checked: number }
  identity_check: IdentityCheckOffer | null
  processed_at: string
  disclaimer: string
  // Signed, redacted summary that the optional AI explainer is allowed to see.
  ai_context: Record<string, unknown>
  ai_token: string
  source?: LinkSource | null // set when the document was scanned from a pasted link
}

export interface LinkSource {
  url: string
  final_url: string
  redirects: string[]
  service: string | null
  content_type: string | null
  filename: string | null
  size: number
}

/** Stage 1: the pasted link checked without opening it. */
export interface LinkCheckResult {
  url: string
  verdict: Verdict
  headline: string
  summary: string
  findings: Finding[]
  link: LinkCheck
  can_fetch: boolean
  fetch_note: string
  service: string | null
}

export type LinkOutcome =
  | 'document' | 'login_page' | 'sign_in_required' | 'web_page' | 'program' | 'archive' | 'blocked' | 'unavailable' | 'unsupported'

/** Stage 2: the server downloaded the link and scanned what it found. */
export interface LinkScanResult {
  outcome: LinkOutcome
  verdict: Verdict
  headline: string
  summary: string
  findings: Finding[]
  links: LinkCheck[]
  steps: string[]
  source: LinkSource | null
  document: AnalysisResult | null
}

export interface LinkCheck {
  url: string
  domain: string
  shown_text: string | null
  location: string
  page: number | null
  bbox: number[] | null
  risk: 'low' | 'suspicious' | 'dangerous'
  reasons: string[]
  official_of: string | null
  intel: { provider: string; verdict: 'malicious' | 'suspicious' | 'clean' | 'unknown' | 'error'; detail: string }[]
}

export interface IdentityCheckOffer {
  available: boolean
  provider: string
  demo: boolean
  masked_id: string | null
  ref: string | null
  reason: string | null
}

export interface IdentityCheckResult {
  status: 'alive' | 'deceased' | 'not_found' | 'unknown'
  severity: 'pass' | 'warn' | 'fail' | 'info'
  title: string
  detail: string
  date_of_death: string | null
  names_match: boolean | null
  provider: string
  demo: boolean
  checked_at: string
}

export interface HiddenText {
  location: string
  page: number | null
  bbox: number[] | null // x0, y0, x1, y1 as fractions of the page or image
  text: string
  reasons: string[]
  before: string
  after: string
  injection_score: number | null
  matches_injection_rules: boolean
}

export interface Explanation {
  summary: string
  key_points: string[]
  next_steps: string[]
  answer: string
  source: 'claude' | 'built-in'
  model: string
  disclaimer: string
}

export const DOC_TYPES: { value: DocumentType; label: string; short: string; hint: string; group: 'business' | 'personal' }[] = [
  { value: 'invoice', label: 'Invoice or quote', short: 'Invoice', hint: 'Supplier invoices, quotes and statements', group: 'business' },
  { value: 'supplier_letter', label: 'Supplier letter', short: 'Letter', hint: 'Bank-detail changes, notices, payment requests', group: 'business' },
  { value: 'contract', label: 'Contract', short: 'Contract', hint: 'Agreements, SLAs, order forms', group: 'business' },
  { value: 'other', label: 'Other document', short: 'Other', hint: 'Any other PDF, Word file or photo', group: 'business' },
  { value: 'sa_id', label: 'SA ID', short: 'SA ID', hint: 'Smart ID card or green ID book', group: 'personal' },
  { value: 'payslip', label: 'Payslip', short: 'Payslip', hint: 'Monthly or weekly payslip', group: 'personal' },
  { value: 'bank_statement', label: 'Bank statement', short: 'Bank', hint: 'Recent statement from any SA bank', group: 'personal' },
  { value: 'proof_of_address', label: 'Proof of address', short: 'Address', hint: 'Utility, municipal, bank or telecoms statement', group: 'personal' },
]

export const docLabel = (t: DocumentType) => DOC_TYPES.find((d) => d.value === t)?.label ?? t

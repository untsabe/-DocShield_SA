export type DocumentType = 'sa_id' | 'payslip' | 'proof_of_address'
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
  processed_at: string
  disclaimer: string
  // Signed, redacted summary that the optional AI explainer is allowed to see.
  ai_context: Record<string, unknown>
  ai_token: string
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

export const DOC_TYPES: { value: DocumentType; label: string; short: string; hint: string }[] = [
  { value: 'sa_id', label: 'SA ID', short: 'SA ID', hint: 'Smart ID card or green ID book' },
  { value: 'payslip', label: 'Payslip', short: 'Payslip', hint: 'Monthly or weekly payslip' },
  { value: 'proof_of_address', label: 'Proof of address', short: 'Address', hint: 'Utility, municipal, bank or telecoms statement' },
]

export const docLabel = (t: DocumentType) => DOC_TYPES.find((d) => d.value === t)?.label ?? t

export type DocumentType = 'sa_id' | 'payslip' | 'proof_of_address'
export type Verdict = 'GREEN' | 'AMBER' | 'RED'
export type FindingStatus = 'pass' | 'warn' | 'fail' | 'info'

export interface Finding {
  id: string
  title: string
  detail: string
  status: FindingStatus
  category: 'validation' | 'consistency' | 'forensics' | 'quality' | 'content'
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
  quality: { width: number; height: number; sharpness: number; brightness: number; glare_ratio: number }
  ela: {
    available: boolean
    image: string | null
    anomaly_ratio: number | null
    level: 'low' | 'moderate' | 'high' | 'not_applicable'
    note: string
  }
  ocr: { available: boolean; engine: string; confidence: number | null; characters: number }
  processed_at: string
  disclaimer: string
}

export const DOC_TYPES: { value: DocumentType; label: string; short: string; hint: string }[] = [
  { value: 'sa_id', label: 'SA ID', short: 'SA ID', hint: 'Smart ID card or green ID book' },
  { value: 'payslip', label: 'Payslip', short: 'Payslip', hint: 'Monthly or weekly payslip' },
  { value: 'proof_of_address', label: 'Proof of address', short: 'Address', hint: 'Utility, municipal, bank or telecoms statement' },
]

export const docLabel = (t: DocumentType) => DOC_TYPES.find((d) => d.value === t)?.label ?? t

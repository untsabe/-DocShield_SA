import type { AnalysisResult, DocumentType, Verdict } from './types'

// Scan history lives only in this browser and holds no personal details:
// no images, names, ID numbers or findings text.
export interface ScanSummary {
  scan_id: string
  document_type: DocumentType
  verdict: Verdict
  risk_score: number
  headline: string
  processed_at: string
  issues: number
}

const KEY = 'docshield.history.v1'
const LIMIT = 50

export function loadHistory(): ScanSummary[] {
  try {
    const raw = localStorage.getItem(KEY)
    const parsed = raw ? JSON.parse(raw) : []
    return Array.isArray(parsed) ? parsed : []
  } catch {
    return []
  }
}

export function saveToHistory(r: AnalysisResult) {
  const entry: ScanSummary = {
    scan_id: r.scan_id,
    document_type: r.document_type,
    verdict: r.verdict,
    risk_score: r.risk_score,
    headline: r.headline,
    processed_at: r.processed_at,
    issues: r.findings.filter((f) => f.status === 'warn' || f.status === 'fail').length,
  }
  try {
    const next = [entry, ...loadHistory().filter((h) => h.scan_id !== r.scan_id)].slice(0, LIMIT)
    localStorage.setItem(KEY, JSON.stringify(next))
  } catch {
    /* storage unavailable (private mode); history is optional */
  }
}

export function clearHistory() {
  try {
    localStorage.removeItem(KEY)
  } catch {
    /* ignore */
  }
}

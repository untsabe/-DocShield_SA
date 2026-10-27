import type { AnalysisResult, DocumentType, Explanation } from './types'

export const MAX_UPLOAD_MB = 10
export const IMAGE_TYPES = ['image/jpeg', 'image/png', 'image/webp', 'image/heic', 'image/heif']
export const DOCUMENT_TYPES = [
  'application/pdf',
  'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
]
export const ACCEPTED = [...IMAGE_TYPES, ...DOCUMENT_TYPES]
export const ACCEPT_ATTR = [...ACCEPTED, '.heic', '.heif', '.pdf', '.docx'].join(',')

/** Browsers don't always report a MIME type (e.g. for .docx or .heic), so fall back to the extension. */
export function fileKind(f: File): 'image' | 'pdf' | 'docx' | null {
  const name = f.name.toLowerCase()
  if (f.type === 'application/pdf' || name.endsWith('.pdf')) return 'pdf'
  if (f.type === DOCUMENT_TYPES[1] || name.endsWith('.docx')) return 'docx'
  if (IMAGE_TYPES.includes(f.type) || /\.(jpe?g|png|webp|heic|heif)$/.test(name)) return 'image'
  return null
}

export class ApiError extends Error {}

export async function analyseDocument(
  file: File,
  documentType: DocumentType,
  consent: boolean,
  signal?: AbortSignal,
): Promise<AnalysisResult> {
  const form = new FormData()
  form.append('file', file)
  form.append('document_type', documentType)
  form.append('consent', String(consent))

  let res: Response
  try {
    res = await fetch('/api/analyze', { method: 'POST', body: form, signal })
  } catch (e) {
    if ((e as Error).name === 'AbortError') throw e
    throw new ApiError('Could not reach the analysis service. Check that the backend is running.')
  }
  if (!res.ok) {
    let message = `Analysis failed (${res.status}).`
    try {
      const body = await res.json()
      if (typeof body.detail === 'string') message = body.detail
    } catch {
      /* non-JSON error body */
    }
    throw new ApiError(message)
  }
  return res.json()
}

export interface Health {
  status: string
  ocr_available: boolean
  heic_supported: boolean
  ai_explainer_available: boolean
  ai_mode?: 'claude' | 'built-in'
}

export async function getHealth(): Promise<Health | null> {
  try {
    const res = await fetch('/api/health')
    return res.ok ? res.json() : null
  } catch {
    return null
  }
}

export const MAX_QUESTION_LENGTH = 300

export async function explainResult(result: AnalysisResult, question: string): Promise<Explanation> {
  let res: Response
  try {
    res = await fetch('/api/explain', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        context: result.ai_context,
        token: result.ai_token,
        question: question.trim() || null,
      }),
    })
  } catch {
    throw new ApiError('Could not reach the analysis service.')
  }
  if (!res.ok) {
    let message = `AI explanation failed (${res.status}).`
    try {
      const body = await res.json()
      if (typeof body.detail === 'string') message = body.detail
    } catch {
      /* non-JSON error body */
    }
    throw new ApiError(message)
  }
  return res.json()
}

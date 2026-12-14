import type { AnalysisResult, DocumentType, Explanation, IdentityCheckResult, LinkCheckResult, LinkScanResult } from './types'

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

/**
 * Every API call goes through here. Requests stay on this site's own (HTTPS) origin,
 * send no cookies, are never cached, and refuse redirects, so a response can't be
 * bounced to another server.
 */
function apiFetch(path: string, init: RequestInit = {}): Promise<Response> {
  if (!path.startsWith('/api/')) throw new ApiError('Invalid API path.')
  return fetch(path, {
    ...init,
    mode: 'same-origin',
    credentials: 'omit',
    cache: 'no-store',
    redirect: 'error',
    // Not 'no-referrer': with it, browsers send "Origin: null" on POSTs and the server's
    // cross-site check refuses the request. 'same-origin' only goes to this site's own API.
    referrerPolicy: 'same-origin',
  })
}

/** The server couldn't tell what kind of document this is; the user must choose. */
export class NeedsTypeError extends ApiError {
  suggestions: DocumentType[]

  constructor(message: string, suggestions: DocumentType[]) {
    super(message)
    this.suggestions = suggestions
  }
}

export async function analyseDocument(
  file: File,
  documentType: DocumentType | 'auto',
  consent: boolean,
  signal?: AbortSignal,
): Promise<AnalysisResult> {
  const form = new FormData()
  form.append('file', file)
  form.append('document_type', documentType)
  form.append('consent', String(consent))

  let res: Response
  try {
    res = await apiFetch('/api/analyze', { method: 'POST', body: form, signal })
  } catch (e) {
    if ((e as Error).name === 'AbortError') throw e
    throw new ApiError('Could not reach the analysis service. Check that the backend is running.')
  }
  if (!res.ok) {
    let message = `Analysis failed (${res.status}).`
    let body: { detail?: unknown } | null = null
    try {
      body = await res.json()
    } catch {
      /* non-JSON error body */
    }
    const detail = body?.detail as { code?: string; message?: string; suggestions?: DocumentType[] } | string | undefined
    if (detail && typeof detail === 'object' && detail.code === 'needs_document_type') {
      throw new NeedsTypeError(detail.message ?? 'Please choose the document type.', detail.suggestions ?? [])
    }
    if (typeof detail === 'string') message = detail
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
    const res = await apiFetch('/api/health')
    return res.ok ? res.json() : null
  } catch {
    return null
  }
}

export const MAX_QUESTION_LENGTH = 300

export async function explainResult(result: AnalysisResult, question: string): Promise<Explanation> {
  let res: Response
  try {
    res = await apiFetch('/api/explain', {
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

export async function verifyIdentity(ref: string, consent: boolean): Promise<IdentityCheckResult> {
  let res: Response
  try {
    res = await apiFetch('/api/verify-identity', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ ref, consent }),
    })
  } catch {
    throw new ApiError('Could not reach the verification service.')
  }
  if (!res.ok) {
    let message = `Verification failed (${res.status}).`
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

/** Turns an error response into ApiError, or NeedsTypeError when the user must pick a document type. */
async function failure(res: Response, fallback: string): Promise<never> {
  let body: { detail?: unknown } | null = null
  try {
    body = await res.json()
  } catch {
    /* non-JSON error body */
  }
  const detail = body?.detail as { code?: string; message?: string; suggestions?: DocumentType[] } | string | undefined
  if (detail && typeof detail === 'object' && detail.code === 'needs_document_type') {
    throw new NeedsTypeError(detail.message ?? 'Please choose the document type.', detail.suggestions ?? [])
  }
  throw new ApiError(typeof detail === 'string' ? detail : `${fallback} (${res.status}).`)
}

async function postJson<T>(path: string, body: unknown, fallback: string, signal?: AbortSignal): Promise<T> {
  let res: Response
  try {
    res = await apiFetch(path, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
      signal,
    })
  } catch (e) {
    if ((e as Error).name === 'AbortError') throw e
    throw new ApiError('Could not reach the analysis service. Check that the backend is running.')
  }
  if (!res.ok) await failure(res, fallback)
  return res.json()
}

/** Stage 1: check a pasted download link without opening it. */
export function checkLink(url: string, consent: boolean, signal?: AbortSignal): Promise<LinkCheckResult> {
  return postJson('/api/link/check', { url, consent }, 'Link check failed', signal)
}

/** Stage 2: the server downloads the link safely and scans what it finds. */
export function scanLink(url: string, documentType: DocumentType | 'auto', consent: boolean, signal?: AbortSignal): Promise<LinkScanResult> {
  return postJson('/api/link/scan', { url, consent, document_type: documentType }, 'Link scan failed', signal)
}

import type { AnalysisResult, DocumentType } from './types'

export const MAX_UPLOAD_MB = 10
export const ACCEPTED = ['image/jpeg', 'image/png', 'image/webp', 'image/heic', 'image/heif']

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
}

export async function getHealth(): Promise<Health | null> {
  try {
    const res = await fetch('/api/health')
    return res.ok ? res.json() : null
  } catch {
    return null
  }
}

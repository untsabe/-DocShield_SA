import { ArrowRight, Camera, CircleCheck, CloudUpload, FileText, House, IdCard, LoaderCircle, Receipt, TriangleAlert, X } from 'lucide-react'
import { useEffect, useRef, useState, type DragEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { ACCEPT_ATTR, analyseDocument, ApiError, fileKind, getHealth, MAX_UPLOAD_MB } from '../lib/api'
import { saveToHistory } from '../lib/history'
import { useScan } from '../lib/scanContext'
import { DOC_TYPES, type DocumentType } from '../lib/types'

const ICONS = { sa_id: IdCard, payslip: Receipt, proof_of_address: House }
const TIPS: Record<DocumentType, string[]> = {
  sa_id: ['Good, even lighting', 'All four corners visible', 'No glare on the card', 'ID number is readable'],
  payslip: ['Whole page in frame', 'Earnings and deductions visible', 'Net pay and pay date readable', 'Photo taken straight on'],
  proof_of_address: ['Whole first page in frame', 'Issuer name visible', 'Statement date readable', 'Full address visible'],
}
const STEPS = ['Checking the file', 'Reading document text', 'Running validation rules', 'Looking for hidden text and edits']

export default function Scan() {
  const [docType, setDocType] = useState<DocumentType>('sa_id')
  const [file, setFile] = useState<File | null>(null)
  const [preview, setPreview] = useState<string | null>(null)
  const [consent, setConsent] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [step, setStep] = useState(0)
  const [dragging, setDragging] = useState(false)
  const [ocrDown, setOcrDown] = useState(false)
  const fileInput = useRef<HTMLInputElement>(null)
  const cameraInput = useRef<HTMLInputElement>(null)
  const abort = useRef<AbortController | null>(null)
  const { setScan } = useScan()
  const navigate = useNavigate()

  useEffect(() => {
    getHealth().then((h) => setOcrDown(!!h && !h.ocr_available))
    return () => {
      abort.current?.abort()
    }
  }, [])

  useEffect(() => {
    if (!preview) return
    return () => URL.revokeObjectURL(preview)
  }, [preview])

  function chooseFile(f: File | null) {
    setFile(f)
    setPreview(f && fileKind(f) === 'image' ? URL.createObjectURL(f) : null)
  }

  useEffect(() => {
    if (!busy) return
    const t = setInterval(() => setStep((s) => Math.min(s + 1, STEPS.length - 1)), 900)
    return () => clearInterval(t)
  }, [busy])

  function pick(f: File | undefined | null) {
    setError(null)
    if (!f) return
    if (!fileKind(f)) {
      setError('Please upload a photo (JPG, PNG, WEBP, HEIC), a PDF or a Word (.docx) document.')
      return
    }
    if (f.size > MAX_UPLOAD_MB * 1024 * 1024) {
      setError(`This file is larger than ${MAX_UPLOAD_MB}MB. Please use a smaller file.`)
      return
    }
    chooseFile(f)
  }

  function onDrop(e: DragEvent) {
    e.preventDefault()
    setDragging(false)
    pick(e.dataTransfer.files?.[0])
  }

  async function submit() {
    if (!file || !consent) return
    setStep(0)
    setBusy(true)
    setError(null)
    abort.current = new AbortController()
    try {
      const result = await analyseDocument(file, docType, consent, abort.current.signal)
      setScan(result, file)
      saveToHistory(result)
      navigate('/results')
    } catch (e) {
      if ((e as Error).name !== 'AbortError') {
        setError(e instanceof ApiError ? e.message : 'Something went wrong. Please try again.')
      }
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="bg-gradient-to-b from-brand-50/60 to-white">
      <div className="container-page py-10 sm:py-14">
        <p className="eyebrow">Document Analysis</p>
        <h1 className="mt-3 text-3xl font-extrabold tracking-tight sm:text-4xl">Scan a Document</h1>
        <p className="mt-3 max-w-2xl text-ink-soft">
          Upload a photo, PDF or Word document of a South African ID, payslip or proof of address to receive a
          document risk assessment.
        </p>

        {ocrDown && (
          <div className="mt-6 flex gap-3 rounded-xl border border-amber-100 bg-amber-50 p-4 text-sm text-amber-700" role="status">
            <TriangleAlert className="h-5 w-5 shrink-0" aria-hidden="true" />
            Text recognition (Tesseract OCR) is not installed on the server. Image checks will run, but document
            details can’t be read, so results will be limited to Amber or Red.
          </div>
        )}

        <div className="card mt-8 p-4 sm:p-8">
          {/* Document type */}
          <fieldset>
            <legend className="text-sm font-semibold">1. Choose the document type</legend>
            <div className="mt-3 grid grid-cols-3 gap-2 sm:gap-3">
              {DOC_TYPES.map((d) => {
                const Icon = ICONS[d.value]
                const active = docType === d.value
                return (
                  <button
                    key={d.value}
                    type="button"
                    onClick={() => setDocType(d.value)}
                    aria-pressed={active}
                    className={`flex flex-col items-center gap-1.5 rounded-xl border px-2 py-3 text-center transition sm:flex-row sm:gap-3 sm:px-4 sm:text-left ${
                      active ? 'border-brand-600 bg-brand-50 text-brand-700 ring-1 ring-brand-600' : 'border-slate-200 hover:border-brand-200'
                    }`}
                  >
                    <Icon className="h-5 w-5 shrink-0" aria-hidden="true" />
                    <span>
                      <span className="block text-sm font-semibold">
                        <span className="sm:hidden">{d.short}</span>
                        <span className="hidden sm:inline">{d.label}</span>
                      </span>
                      <span className="hidden text-xs text-ink-muted sm:block">{d.hint}</span>
                    </span>
                  </button>
                )
              })}
            </div>
          </fieldset>

          {/* Upload */}
          <div className="mt-8">
            <p className="text-sm font-semibold">2. Upload a Document</p>
            <div className="mt-3 grid gap-4 lg:grid-cols-[1fr_260px]">
              <div
                onDragOver={(e) => {
                  e.preventDefault()
                  setDragging(true)
                }}
                onDragLeave={() => setDragging(false)}
                onDrop={onDrop}
                className={`relative flex min-h-[260px] flex-col items-center justify-center rounded-2xl border-2 border-dashed p-6 text-center transition ${
                  dragging ? 'border-brand-600 bg-brand-50' : 'border-brand-200 bg-white'
                }`}
              >
                {file && !preview ? (
                  <div className="flex w-full flex-col items-center">
                    <FileText className="h-14 w-14 text-brand-600" aria-hidden="true" />
                    <div className="mt-3 flex items-center justify-center gap-2 text-sm">
                      <CircleCheck className="h-4 w-4 text-safe-600" aria-hidden="true" />
                      <span className="max-w-[16rem] truncate font-medium">{file.name}</span>
                      <span className="text-ink-muted">({(file.size / 1024 / 1024).toFixed(1)}MB)</span>
                      <button type="button" onClick={() => chooseFile(null)} className="rounded p-1 text-ink-muted hover:bg-slate-100" aria-label="Remove file">
                        <X className="h-4 w-4" />
                      </button>
                    </div>
                    <p className="mt-1 text-xs text-ink-muted">
                      {fileKind(file) === 'pdf' ? 'PDF document' : 'Word document'}: checked for hidden text and edits
                    </p>
                  </div>
                ) : preview && file ? (
                  <div className="w-full">
                    <img src={preview} alt="Selected document preview" className="mx-auto max-h-56 rounded-lg object-contain shadow" />
                    <div className="mt-4 flex items-center justify-center gap-2 text-sm">
                      <CircleCheck className="h-4 w-4 text-safe-600" aria-hidden="true" />
                      <span className="max-w-[16rem] truncate font-medium">{file.name}</span>
                      <span className="text-ink-muted">({(file.size / 1024 / 1024).toFixed(1)}MB)</span>
                      <button type="button" onClick={() => chooseFile(null)} className="rounded p-1 text-ink-muted hover:bg-slate-100" aria-label="Remove file">
                        <X className="h-4 w-4" />
                      </button>
                    </div>
                  </div>
                ) : (
                  <>
                    <CloudUpload className="h-12 w-12 text-brand-600" aria-hidden="true" />
                    <p className="mt-3 text-lg font-semibold">
                      <span className="hidden sm:inline">Drag &amp; drop a photo or document</span>
                      <span className="sm:hidden">Tap to upload a photo or document</span>
                    </p>
                    <p className="text-sm text-ink-muted">or choose a file</p>
                    <p className="mt-2 text-xs text-ink-muted">
                      Photos (JPG, PNG, WEBP, HEIC), PDF or Word .docx (max {MAX_UPLOAD_MB}MB)
                    </p>
                  </>
                )}
                <div className="mt-5 flex flex-col gap-2 sm:flex-row">
                  <button type="button" className="btn-primary" onClick={() => fileInput.current?.click()}>
                    <CloudUpload className="h-4 w-4" aria-hidden="true" /> {file ? 'Choose another file' : 'Choose file'}
                  </button>
                  <button type="button" className="btn-secondary" onClick={() => cameraInput.current?.click()}>
                    <Camera className="h-4 w-4" aria-hidden="true" /> Use camera
                  </button>
                </div>
                <input
                  ref={fileInput}
                  type="file"
                  accept={ACCEPT_ATTR}
                  className="sr-only"
                  onChange={(e) => {
                    pick(e.target.files?.[0])
                    e.target.value = ''
                  }}
                />
                <input
                  ref={cameraInput}
                  type="file"
                  accept="image/*"
                  capture="environment"
                  className="sr-only"
                  onChange={(e) => {
                    pick(e.target.files?.[0])
                    e.target.value = ''
                  }}
                />
              </div>
              <aside className="rounded-2xl bg-slate-50 p-5">
                <h2 className="text-sm font-semibold">Good photo tips</h2>
                <ul className="mt-3 space-y-2.5 text-sm text-ink-soft">
                  {TIPS[docType].map((t) => (
                    <li key={t} className="flex gap-2">
                      <CircleCheck className="h-4 w-4 shrink-0 text-safe-600" aria-hidden="true" /> {t}
                    </li>
                  ))}
                </ul>
              </aside>
            </div>
          </div>

          {/* Consent */}
          <label className="mt-8 flex cursor-pointer gap-3 rounded-xl border border-slate-200 p-4 text-sm">
            <input
              type="checkbox"
              checked={consent}
              onChange={(e) => setConsent(e.target.checked)}
              className="mt-0.5 h-5 w-5 shrink-0 rounded border-slate-300 accent-brand-600"
            />
            <span className="text-ink-soft">
              I confirm that I am authorised to process this document and consent to it being analysed for document
              screening purposes, in line with the Protection of Personal Information Act (POPIA). The document is
              processed in memory and is not stored.{' '}
              <Link to="/privacy" className="font-medium text-brand-600 underline-offset-2 hover:underline">
                Learn how we protect your data.
              </Link>
            </span>
          </label>

          {error && (
            <div className="mt-4 flex gap-2 rounded-xl border border-danger-100 bg-danger-50 p-4 text-sm text-danger-700" role="alert">
              <TriangleAlert className="h-5 w-5 shrink-0" aria-hidden="true" /> {error}
            </div>
          )}

          <button type="button" onClick={submit} disabled={!file || !consent || busy} className="btn-primary mt-6 w-full py-4 text-base">
            {busy ? (
              <>
                <LoaderCircle className="h-5 w-5 animate-spin" aria-hidden="true" /> {STEPS[step]}…
              </>
            ) : (
              <>
                Analyse Document <ArrowRight className="h-5 w-5" aria-hidden="true" />
              </>
            )}
          </button>
          {(!file || !consent) && !busy && (
            <p className="mt-2 text-center text-xs text-ink-muted">
              {!file ? 'Upload a document to continue.' : 'Tick the consent box to continue.'}
            </p>
          )}
        </div>
      </div>
    </div>
  )
}

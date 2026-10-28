import { createContext, useCallback, useContext, useState, type ReactNode } from 'react'
import type { AnalysisResult } from './types'

// The latest result and the uploaded image are held in memory only and are
// cleared when the page is closed or a new scan starts.
interface ScanState {
  result: AnalysisResult | null
  imageUrl: string | null
  file: File | null // kept in memory so the type can be changed without uploading again
  setScan: (result: AnalysisResult, file: File | null) => void
  clearScan: () => void
}

const Ctx = createContext<ScanState | null>(null)

export function ScanProvider({ children }: { children: ReactNode }) {
  const [result, setResult] = useState<AnalysisResult | null>(null)
  const [imageUrl, setImageUrl] = useState<string | null>(null)
  const [file, setFile] = useState<File | null>(null)

  // file is null when the document was downloaded from a link (it never reaches the browser).
  const setScan = useCallback((r: AnalysisResult, file: File | null) => {
    setImageUrl((old) => {
      if (old) URL.revokeObjectURL(old)
      return file ? URL.createObjectURL(file) : null
    })
    setFile(file)
    setResult(r)
  }, [])

  const clearScan = useCallback(() => {
    setImageUrl((old) => {
      if (old) URL.revokeObjectURL(old)
      return null
    })
    setFile(null)
    setResult(null)
  }, [])

  return <Ctx.Provider value={{ result, imageUrl, file, setScan, clearScan }}>{children}</Ctx.Provider>
}

// eslint-disable-next-line react-refresh/only-export-components
export function useScan() {
  const v = useContext(Ctx)
  if (!v) throw new Error('useScan must be used inside ScanProvider')
  return v
}

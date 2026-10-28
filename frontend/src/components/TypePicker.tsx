import { Files, FileText, House, IdCard, Landmark, Mail, Receipt, Sparkles, Wallet } from 'lucide-react'
import { DOC_TYPES, type DocumentType } from '../lib/types'

export const TYPE_ICONS = {
  invoice: Receipt, supplier_letter: Mail, contract: FileText, other: Files,
  sa_id: IdCard, payslip: Wallet, bank_statement: Landmark, proof_of_address: House,
}

// Types the user can't pick (IDs are no longer offered as an option).
const HIDDEN: DocumentType[] = ['sa_id']

/** Every document type as a button; likely types are listed first and marked. */
export function TypePicker({
  suggestions = [],
  current,
  disabled,
  onPick,
}: {
  suggestions?: DocumentType[]
  current?: DocumentType
  disabled?: boolean
  onPick: (t: DocumentType) => void
}) {
  const options = DOC_TYPES.filter((d) => !HIDDEN.includes(d.value))
  const likely = suggestions.filter((s) => !HIDDEN.includes(s))
  const ordered = [
    ...likely.map((s) => options.find((d) => d.value === s)!).filter(Boolean),
    ...options.filter((d) => !likely.includes(d.value)),
  ]
  return (
    <div className="grid grid-cols-2 gap-2 sm:gap-3 lg:grid-cols-4">
      {ordered.map((d) => {
        const Icon = TYPE_ICONS[d.value]
        const isLikely = likely.includes(d.value)
        const active = current === d.value
        return (
          <button
            key={d.value}
            type="button"
            disabled={disabled || active}
            onClick={() => onPick(d.value)}
            className={`relative flex flex-col items-center gap-1.5 rounded-xl border px-2 py-3 text-center transition disabled:cursor-not-allowed sm:flex-row sm:gap-3 sm:px-4 sm:text-left ${
              active
                ? 'border-brand-600 bg-brand-50 text-brand-700 ring-1 ring-brand-600'
                : isLikely
                  ? 'border-brand-200 bg-brand-50/50 hover:border-brand-600'
                  : 'border-slate-200 bg-white hover:border-brand-200'
            } ${disabled && !active ? 'opacity-60' : ''}`}
          >
            {isLikely && (
              <span className="absolute -top-2 right-2 flex items-center gap-1 rounded-full bg-brand-600 px-2 py-0.5 text-[10px] font-semibold text-white">
                <Sparkles className="h-3 w-3" aria-hidden="true" /> Likely
              </span>
            )}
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
  )
}

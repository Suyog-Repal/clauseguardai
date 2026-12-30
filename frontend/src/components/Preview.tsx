import { useState } from 'react'
import { AlertTriangle, CheckCircle2, FileText, RefreshCw, RotateCcw, LockKeyhole } from 'lucide-react'
import type { ParsedContract } from '../lib/api'
import { fileSize } from '../lib/files'
import { Button } from './ui/button'

interface Props {
  result: ParsedContract
  replace: () => void
  reset: () => void
}

export function Preview({ result, replace, reset }: Props) {
  const { metadata, clauses, warnings } = result
  const [selected, setSelected] = useState(clauses[0]?.id)

  function select(id: string, fromOutline = true) {
    setSelected(id)
    const target = document.getElementById((fromOutline ? 'text-' : 'nav-') + id)
    if (fromOutline || window.matchMedia('(min-width: 1024px)').matches) {
      target?.scrollIntoView({ block: 'nearest' })
    }
    if (fromOutline) target?.focus({ preventScroll: true })
  }

  return <section className="mt-5 space-y-4">
    <div className="flex flex-wrap items-center gap-3 rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
      <FileText className="text-blue-700" />
      <div className="min-w-0 flex-auto">
        <h2 className="font-semibold wrap-anywhere"><bdi>{metadata.filename}</bdi></h2>
        <div role="status" className="mt-1 flex flex-wrap items-center gap-2 text-xs text-slate-600">
          <span className="flex items-center gap-1 font-medium text-emerald-800"><CheckCircle2 size={14} />Parsed</span>
          <span>{fileSize(metadata.size_bytes)}</span>·
          <span>{metadata.clause_count} {metadata.clause_count === 1 ? 'clause' : 'clauses'}</span>
          · {warnings.length} {warnings.length === 1 ? 'warning' : 'warnings'}
        </div>
      </div>
      <div className="flex flex-wrap gap-1">
        <Button variant="ghost" className="w-auto border border-slate-200 px-3" onClick={replace}><RefreshCw />Replace document</Button>
        <Button variant="ghost" className="w-auto px-3" onClick={reset}><RotateCcw />Start over</Button>
      </div>
    </div>
    {warnings.length > 0 && <details open className="rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-950">
      <summary className="cursor-pointer font-semibold"><AlertTriangle className="mr-2 inline" size={16} />Extraction warnings ({warnings.length})</summary>
      <ul className="mt-2 list-disc space-y-1 pl-5">
        {warnings.map(w => <li key={w.code}>{w.message} {w.clause_id &&
          <button onClick={() => select(w.clause_id!)} className="font-medium underline">Show first</button>}</li>)}
      </ul>
    </details>}
    <div className="grid overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm lg:grid-cols-[16rem_minmax(0,1fr)]">
      <nav aria-label="Clause outline" className="min-w-0 border-b border-slate-200 bg-slate-50 lg:border-r lg:border-b-0">
        <h2 className="border-b border-slate-200 px-4 py-3 text-sm font-semibold">Clause outline</h2>
        <div className="max-h-40 overflow-y-auto p-2 lg:h-[55vh] lg:max-h-none">
          {clauses.map((c, i) => <button key={c.id} id={'nav-' + c.id}
            onClick={() => select(c.id)} aria-current={selected === c.id ? 'true' : undefined}
            style={{ paddingLeft: 10 + Math.min(c.level, 4) * 12 }}
            className="flex w-full items-center gap-2 rounded-md py-2.5 pr-2 text-left text-sm text-slate-700 hover:bg-slate-100 aria-[current]:bg-blue-100 aria-[current]:font-semibold aria-[current]:text-blue-900">
            <span className="text-xs text-slate-600 tabular-nums">{i + 1}</span>
            <span className="truncate">{c.text.split('\n', 1)[0]}</span>
          </button>)}
        </div>
      </nav>
      <div className="min-w-0">
        <h2 className="border-b border-slate-200 px-5 py-3 text-sm font-semibold">Extracted text</h2>
        <div className="h-[55vh] overflow-y-auto p-3 sm:p-5">
          {clauses.map(c => <button key={c.id} id={'text-' + c.id} onClick={() => select(c.id, false)}
            aria-pressed={selected === c.id}
            className="mb-2 block w-full rounded-md border-l-3 border-transparent p-3 text-left select-text hover:bg-slate-50 aria-pressed:border-blue-600 aria-pressed:bg-blue-50">
            <span className="mb-1.5 block text-xs font-medium text-slate-600 capitalize wrap-anywhere">
              {c.kind} · {c.sources[0]}{c.sources.length > 1 && ' – ' + c.sources.at(-1)}
            </span>
            <span className={'block leading-7 whitespace-pre-wrap wrap-anywhere ' + (c.kind === 'heading' ? 'font-semibold' : '')}>{c.text}</span>
          </button>)}
        </div>
      </div>
    </div>
    <div className="flex flex-wrap items-center justify-end gap-3 text-sm text-slate-600">
      AI review is not available yet.
      <Button disabled><LockKeyhole />Start AI review</Button>
    </div>
  </section>
}


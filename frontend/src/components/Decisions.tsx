import { useEffect, useRef, useState } from 'react'
import { Download, FileText, LoaderCircle, Undo2 } from 'lucide-react'
import { draftsOf, tally, undo } from '../lib/decisions'
import { download, exportReview, type ExportResult, type Format } from '../lib/exports'
import { byRisk } from '../lib/redline'
import type { ReviewReport } from '../lib/reviews'
import type { SessionProps } from '../lib/session'
import { ErrorState } from './States'
import { Button } from './ui/button'
import { DecisionLabel, StatusLabel } from './ui/marks'

export function UndoButton({ session, update }: SessionProps) {
  const title = session.report?.findings.find(f => f.id === session.history.at(-1)?.id)?.title
  return <Button variant="ghost" disabled={!title} onClick={() => update(undo(session))} aria-label={title ? 'Undo last decision: ' + title : 'Undo last decision'}><Undo2 />Undo</Button>
}

export function DecisionPanel({ session, update, report, pick }: SessionProps & { report: ReviewReport; pick: (id: string) => void }) {
  const { decisions, notes } = session
  const t = tally(report, decisions)
  const drafts = draftsOf(report)
  const rows = [...t.open].sort((a, b) => Number(!!decisions[a.id]) - Number(!!decisions[b.id]) || byRisk(a, b))
  const figures: Array<[string, number]> = [['Accepted', t.accepted], ['Accepted with edits', t.edited], ['Rejected', t.rejected],
    ...(t.kept ? [['Kept as is', t.kept] as [string, number]] : []), ['Deferred', t.deferred], ['Pending', t.pending], ['Escalated', t.escalated]]
  return <div className="space-y-6 px-4 py-4 text-sm sm:px-5">
    <section><div className="flex items-center justify-between gap-2"><h2 className="text-base font-semibold">{t.total - t.pending} of {t.total} decided</h2><UndoButton session={session} update={update} /></div>
      <dl className="mt-2 border-t border-line">{figures.map(([name, n]) => <div key={name} className="flex justify-between border-b border-hair py-1.5">
        <dt className="text-soft">{name}</dt><dd className="font-semibold tabular-nums">{n}</dd></div>)}</dl>
      <p className="mt-2 text-xs text-soft">Escalated findings are also counted under their decision.</p></section>
    <section><h2 className="text-base font-semibold">Findings that need a decision</h2>
      {rows.length ? <ul className="mt-2 divide-y divide-line border-y border-line">{rows.map(f => <li key={f.id}><button onClick={() => pick(f.id)} className="w-full py-2.5 text-left hover:bg-paper focus-visible:-outline-offset-2">
        <span className="flex flex-wrap items-baseline justify-between gap-x-3"><span className="font-semibold">{f.title}</span><DecisionLabel value={decisions[f.id]} kept={!drafts.has(f.id)} /></span>
        <span className="text-xs"><StatusLabel status={f.status} /></span>
        {notes[f.id]?.trim() && <span className="mt-1 line-clamp-2 block text-soft wrap-anywhere">{notes[f.id]}</span>}</button></li>)}</ul>
        : <p className="mt-1 text-soft">None of the results needs one. This is not a legal approval.</p>}</section>
    <Export session={session} update={update} incomplete={report.status === 'incomplete'} pending={t.pending} ready={t.accepted + t.edited} />
  </div>
}

function Export({ session, update, incomplete, pending, ready }: SessionProps & { incomplete: boolean; pending: number; ready: number }) {
  const [busy, setBusy] = useState<Format | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [done, setDone] = useState<{ format: Format; result: ExportResult; decisions: object } | null>(null)
  const active = useRef<AbortController | null>(null)
  useEffect(() => () => active.current?.abort(), [])
  const shown = done?.decisions === session.decisions ? done : null // an older export no longer matches
  const typing = Object.keys(session.drafts).length > 0

  async function run(format: Format) {
    const controller = new AbortController()
    active.current = controller
    setBusy(format); setError(null); setDone(null)
    try {
      const result = await exportReview(session, format, controller.signal)
      if (controller.signal.aborted) return
      download(result)
      setDone({ format, result, decisions: session.decisions })
    } catch (err) {
      if (!controller.signal.aborted) setError(err instanceof Error ? err.message : 'The file could not be created.')
    } finally {
      if (!controller.signal.aborted) setBusy(null)
    }
  }
  const icon = (format: Format, Icon: typeof Download) => busy === format ? <LoaderCircle className="motion-safe:animate-spin" /> : <Icon />
  return <section aria-label="Export" className="space-y-4 border-t border-line pt-5">
    <h2 className="text-base font-semibold">Export</h2>
    {(incomplete || pending > 0 || typing) && <ul className="space-y-1 rounded-md bg-caution-tint px-3.5 py-2.5 text-caution">
      {incomplete && <li>This review is incomplete. The report will say so on its first page.</li>}
      {pending > 0 && <li>{pending} {pending === 1 ? 'finding is' : 'findings are'} still pending and will be listed as unresolved.</li>}
      {typing && <li>You have wording that is not saved yet. It will not be exported.</li>}</ul>}
    <div><label htmlFor="reviewer" className="mb-1 block font-semibold">Your name (optional)</label>
      <input id="reviewer" autoComplete="name" maxLength={120} value={session.reviewer} onChange={e => update({ reviewer: e.target.value })} className="h-10 w-full rounded-md border border-line bg-paper px-2.5" />
      <p className="mt-1 text-xs text-soft">Shown in the report as self-entered.</p></div>
    <div><h3 className="font-semibold">Review report</h3><p className="mb-2 text-soft">Findings, evidence, decisions, notes and unresolved risks.</p>
      <div className="grid grid-cols-2 gap-2"><Button variant="outline" disabled={!!busy} onClick={() => run('report_pdf')}>{icon('report_pdf', FileText)}PDF report</Button>
        <Button variant="outline" disabled={!!busy} onClick={() => run('report_docx')}>{icon('report_docx', FileText)}Word report</Button></div></div>
    <div><h3 className="font-semibold">Revised contract</h3>
      <p className="mb-2 text-soft">{ready ? `A copy of your Word file with the ${ready === 1 ? 'one change' : ready + ' changes'} you accepted. They are written in directly, not as tracked changes. Everything else stays as it was.` : 'Accept or edit at least one suggestion first.'}</p>
      <Button className="w-full" disabled={!!busy || !ready} onClick={() => run('revised_docx')}>{icon('revised_docx', Download)}Download revised contract</Button></div>
    {error && <ErrorState>{error}</ErrorState>}
    <div role="status">{busy ? <span className="sr-only">Creating the file</span> : shown && <div className={'rounded-md px-3.5 py-3 ' + (shown.result.withheld.length ? 'bg-caution-tint' : 'bg-tint')}>
      <p className="font-semibold wrap-anywhere">{shown.result.content ? 'Downloaded ' + shown.result.filename : 'No file was created. None of the changes could be placed safely.'}</p>
      {shown.format === 'revised_docx' && shown.result.content && <p className="mt-0.5">{shown.result.applied.length} of {ready} accepted changes included. Compare it with the original before you send it.</p>}
      {shown.result.withheld.length > 0 && <><p className="mt-2 font-semibold text-caution">Left out of the revised contract</p>
        <ul className="mt-1 space-y-1.5">{shown.result.withheld.map(w => <li key={w.finding_id}><strong className="font-semibold">{w.title}: </strong>{w.reason}</li>)}</ul></>}
    </div>}</div>
  </section>
}

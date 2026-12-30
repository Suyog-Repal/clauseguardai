import { memo, useMemo, useState } from 'react'
import { AlertTriangle, ChevronDown } from 'lucide-react'
import type { ParsedContract } from '../lib/api'
import { approved, draftsOf, type Decisions } from '../lib/decisions'
import type { Finding, ReviewReport } from '../lib/reviews'
import { clauseTitle, segments, type Segment } from '../lib/redline'
import { RevisionList } from './Revisions'
import { DecisionLabel, Diff, StatusLabel } from './ui/marks'

type Clause = ParsedContract['clauses'][number]
const modes = { markup: 'Markup', original: 'Original', suggested: 'Suggested', approved: 'Approved' }
type Mode = keyof typeof modes

const tone = (f: Finding) => f.status === 'VIOLATION' ? 'decoration-risk' : f.status === 'COMPLIANT' ? 'decoration-good' : 'decoration-caution'

function Marked({ segment, mode, active, pick }: { segment: Segment; mode: Mode; active: boolean; pick: (id: string) => void }) {
  const { text, mark } = segment
  if (!mark) return <>{text}</>
  const accepted = mark.action === 'accept' || mark.action === 'edit'
  const edited = mark.kind === 'edit' && mark.proposed !== null && mark.action !== 'reject' && (mode !== 'approved' || accepted)
  // Pointer shortcut only. The buttons under each clause do the same for keyboards.
  return <span id={'mark-' + mark.finding.id} onClick={() => pick(mark.finding.id)}
    className={'cursor-pointer rounded-xs box-decoration-clone transition-colors ' + (active ? 'bg-tint ring-2 ring-tint ' : 'hover:bg-tint/60 ') +
      (edited && mode !== 'original' ? '' : 'underline underline-offset-4 ' + (mark.kind === 'withheld' ? 'decoration-risk decoration-dashed' : 'decoration-dotted decoration-2 ' + tone(mark.finding)))}>
    {edited && mode === 'markup' ? <><span className="sr-only">{accepted ? 'Accepted change: ' : 'Suggested change: '}</span><Diff before={text} after={mark.proposed!} /></>
      : edited && (mode === 'suggested' || mode === 'approved') ? <Diff before={text} after={mark.proposed!} show="after" /> : text}
  </span>
}

const ClauseBlock = memo(function ClauseBlock({ clause: c, parts, findings, mode, current, selected, unread, decisions, drafted, pick }: {
  clause: Clause; parts: Segment[]; findings: Finding[]; mode: Mode; current: boolean; selected: string | null; unread: boolean; decisions: Decisions; drafted: Set<string>; pick: (id: string) => void
}) {
  const source = c.sources[0] + (c.sources.length > 1 ? '–' + c.sources.at(-1) : '')
  return <article id={'text-' + c.id} tabIndex={-1} aria-label={'Clause at ' + source} aria-current={current ? 'true' : undefined}
    className="scroll-mt-4 px-5 py-3.5 outline-none aria-[current]:bg-ground/50 sm:grid sm:grid-cols-[3.25rem_minmax(0,1fr)] sm:px-8">
    <div className="pt-1 text-xs text-soft tabular-nums wrap-anywhere" title="Position in the document">{source}</div>
    <div>
      {c.section.length > 0 && <p className="mb-1 text-xs text-soft wrap-anywhere">{c.section.join(' › ')}</p>}
      <p className={'font-doc text-[1.0625rem] leading-7.5 whitespace-pre-wrap wrap-anywhere ' + (c.kind === 'heading' ? 'font-semibold' : '')}>
        {parts.map((s, i) => <Marked key={i} segment={s} mode={mode} active={!!s.mark && s.mark.finding.id === selected} pick={pick} />)}</p>
      {findings.length > 0 && <div className="mt-2 flex flex-wrap gap-2">{findings.map(f =>
        <button key={f.id} onClick={() => pick(f.id)} aria-pressed={selected === f.id}
          className="inline-flex min-h-8 flex-wrap items-center gap-x-2 rounded-md border border-line bg-paper px-2.5 py-1 text-left text-xs transition-colors hover:border-plum aria-pressed:border-plum aria-pressed:bg-tint">
          {f.title}<StatusLabel status={f.status} />{decisions[f.id] && <DecisionLabel value={decisions[f.id]} kept={!drafted.has(f.id)} />}</button>)}</div>}
      {unread && <p className="mt-2 flex items-center gap-1.5 text-xs font-semibold text-risk"><AlertTriangle size={14} aria-hidden />Not analyzed. Review this clause yourself.</p>}
      {c.text_status === 'proposed_final' && <p className="mt-2 flex items-center gap-1.5 text-xs font-semibold text-caution"><AlertTriangle size={14} aria-hidden />Proposed final text · Not accepted</p>}
      {c.revisions.length > 0 && <details className="mt-2 text-sm">
        <summary className="inline-flex items-center gap-1.5 rounded-sm py-1 text-xs font-semibold text-caution hover:underline">
          Human review required · {c.revisions.length} tracked {c.revisions.length === 1 ? 'change' : 'changes'}<ChevronDown size={14} className="chevron transition-transform" aria-hidden /></summary>
        <RevisionList revisions={c.revisions} />
      </details>}
    </div>
  </article>
})

export function ContractDocument({ parsed, report, decisions, selected, current, jump, pick }: {
  parsed: ParsedContract; report: ReviewReport | null; decisions: Decisions; selected: string | null; current: string | undefined
  jump: (id: string) => void; pick: (id: string) => void
}) {
  const [mode, setMode] = useState<Mode>('markup')
  const { clauses, warnings, removed } = parsed
  const rows = useMemo(() => clauses.map(clause => ({
    clause, parts: segments(clause.text, clause.id, report, decisions),
    findings: report?.findings.filter(f => f.clause_id === clause.id) ?? [],
    unread: report?.unanalyzed_clause_ids.includes(clause.id) ?? false,
  })), [clauses, report, decisions])
  const drafted = useMemo(() => new Set(report ? draftsOf(report).keys() : []), [report])
  const edits = report?.recommendations.some(r => r.original_text)

  return <section aria-label="Contract text" className="flex min-w-0 flex-col lg:min-h-0">
    <div className="flex min-h-13 flex-wrap items-center gap-x-4 gap-y-2 border-b border-line px-3 py-1.5 sm:px-6">
      <select aria-label="Go to clause" value={current ?? clauses[0]?.id} onChange={e => jump(e.target.value)}
        className="h-10 min-w-0 flex-1 basis-40 rounded-md border border-line bg-paper px-2.5 text-sm xl:hidden">
        {clauses.map((c, i) => <option key={c.id} value={c.id}>{i + 1}. {clauseTitle(c.text)}</option>)}
      </select>
      {edits ? <div role="group" aria-label="Contract view" className="flex rounded-md bg-ink/6 p-0.5">
        {(Object.keys(modes) as Mode[]).map(m => <button key={m} aria-pressed={mode === m} onClick={() => setMode(m)}
          className="h-9 rounded-[5px] px-2 text-[0.8125rem] sm:px-3 sm:text-sm font-medium text-soft transition-colors hover:text-ink aria-pressed:bg-paper aria-pressed:text-ink aria-pressed:shadow-xs">{modes[m]}</button>)}
      </div> : <h2 className="hidden text-sm font-semibold xl:block">Contract text</h2>}
      {edits && mode === 'markup' && <p className="ml-auto hidden text-xs text-soft 2xl:block"><del className="text-risk">Removed</del> · <ins className="bg-tint text-plum-dark decoration-plum">Suggested</ins></p>}
    </div>
    <div className="relative flex-1 p-3 sm:p-6 lg:min-h-0 lg:overflow-y-auto" tabIndex={0} role="region" aria-label="Clauses">
      <div className="mx-auto max-w-3xl space-y-3">
        {edits && mode === 'suggested' && <p role="status" className="appear rounded-md bg-tint px-4 py-2.5 text-sm text-plum-dark"><strong className="font-semibold">Preview only.</strong> None of these changes are approved or part of the contract.</p>}
        {edits && mode === 'approved' && <p role="status" className="appear rounded-md bg-tint px-4 py-2.5 text-sm text-plum-dark"><strong className="font-semibold">{Object.values(decisions).some(approved) ? 'Only changes you accepted.' : 'You have not accepted any changes.'}</strong> The exported file leaves out any that cannot be placed safely.</p>}
        {warnings.length > 0 && <Notes title={`Extraction warnings (${warnings.length})`}>
          <ul className="space-y-1.5">{warnings.map(w => <li key={w.code}>{w.message} {w.clause_id &&
            <button onClick={() => jump(w.clause_id!)} className="font-semibold text-plum underline">Show first</button>}</li>)}</ul>
        </Notes>}
        {removed.length > 0 && <Notes title={`Removed by tracked changes (${removed.length})`} open>
          <p>These paragraphs are absent from the proposed final text. Their removal has not been accepted.</p>
          <ul className="mt-2 space-y-3">{removed.map(r => <li key={r.source}>
            <div className="text-xs text-soft wrap-anywhere">{r.source}{r.section.length > 0 && ' · ' + r.section.join(' › ')}</div>
            <RevisionList revisions={r.revisions} /></li>)}</ul>
        </Notes>}
        <div className="rounded-sm border border-line bg-paper py-5 shadow-[0_16px_36px_-28px_rgb(53_32_47/.5)]">
          {rows.map(r => <ClauseBlock key={r.clause.id} {...r} mode={mode} decisions={decisions} drafted={drafted} current={current === r.clause.id}
            selected={r.findings.some(f => f.id === selected) ? selected : null} pick={pick} />)}
        </div>
      </div>
    </div>
  </section>
}

function Notes({ title, open, children }: { title: string; open?: boolean; children: React.ReactNode }) {
  return <details open={open} className="rounded-md bg-caution-tint px-4 py-1 text-sm">
    <summary className="flex min-h-9 items-center gap-2 font-semibold text-caution"><AlertTriangle size={15} aria-hidden />{title}<ChevronDown size={16} className="chevron ml-auto transition-transform" aria-hidden /></summary>
    <div className="pt-1 pb-3">{children}</div>
  </details>
}

import { useState, type ReactNode } from 'react'
import { ChevronDown, ChevronLeft, ChevronRight, LocateFixed } from 'lucide-react'
import { steps, type Finding, type Recommendation, type ReviewReport, type Status } from '../lib/reviews'
import { parties } from '../lib/playbooks'
import { draftsOf, needsDecision, tally, type Decision } from '../lib/decisions'
import { byRisk } from '../lib/redline'
import { panels, type SessionProps } from '../lib/session'
import { DecisionForm } from './Decision'
import { DecisionPanel, UndoButton } from './Decisions'
import { EmptyState } from './States'
import { Button } from './ui/button'
import { ConfidenceLevel, DecisionLabel, Diff, DispositionLabel, Escalated, Risk, StatusLabel } from './ui/marks'

function Items({ title, items }: { title: string; items: string[] }) {
  return items.length > 0 && <div><h5 className="mb-1 font-semibold">{title}</h5>
    <ul className="list-disc space-y-1 pl-4.5 text-soft marker:text-line">{items.map((x, i) => <li key={i}>{x}</li>)}</ul></div>
}

function Block({ title, children }: { title: string; children: ReactNode }) {
  return <div><h4 className="mb-1 text-xs font-semibold text-soft">{title}</h4>{children}</div>
}

const headings = { replacement: 'Proposed replacement', conditional: 'Conditional wording', clarification: 'Clarification needed' }

function Suggestion({ item, decision }: { item: Recommendation; decision?: Decision }) {
  const doc = 'font-doc text-base leading-7 whitespace-pre-wrap wrap-anywhere'
  return <div className="overflow-hidden rounded-md border border-line">
    <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-0.5 border-b border-line bg-ground/60 px-3.5 py-2.5">
      <h4 className="font-semibold">{headings[item.kind]}</h4><DispositionLabel value={item.disposition} />
      {item.proposed_text && <p className="w-full text-xs text-soft">{decision ? 'AI suggestion, kept as drafted.' : 'Awaiting human approval.'} {item.disposition === 'verified_suggestion' && 'It passed every automated check, which is not legal approval.'}</p>}
    </div>
    <div className="space-y-3 p-3.5">
      {item.withheld_reason && <p><strong className="font-semibold">Why it was withheld: </strong>{item.withheld_reason}</p>}
      {item.original_text && <Block title="Original wording"><p className={doc}>{item.proposed_text
        ? <Diff before={item.original_text} after={item.proposed_text} show="before" /> : item.original_text}</p></Block>}
      {item.original_text && item.proposed_text && <Block title="Proposed wording"><p className={doc}>
        <Diff before={item.original_text} after={item.proposed_text} show="after" /></p></Block>}
      {decision?.action === 'edit' && decision.text && item.original_text && <Block title="Your wording"><p className={doc}><Diff before={item.original_text} after={decision.text} show="after" /></p></Block>}
      <Items title={item.disposition === 'clarification' ? 'Questions to answer' : 'Settle before use'} items={item.unresolved_issues} />
      {item.explanation && <p className="text-soft">{item.explanation} {item.business_rationale}</p>}
    </div>
  </div>
}

function FindingRow({ finding: f, draft, open, toggle, show, session, update }: SessionProps & {
  finding: Finding; draft?: Recommendation; open: boolean; toggle: () => void; show: () => void
}) {
  const escalations = f.escalation_reasons.map(r => r.message)
  const passed = draft?.checks.filter(c => c.outcome === 'passed').length ?? 0
  const confidence = f.confidence.reasons.filter(r => (r.effect !== 'supports' || f.confidence.level === 'high') && !escalations.includes(r.message))
  return <li id={'finding-' + f.id} className={'scroll-mt-2 border-b border-line text-sm transition-colors ' + (open ? 'bg-paper' : 'hover:bg-paper/70')}>
    <h3><button aria-expanded={open} aria-controls={'detail-' + f.id} onClick={toggle} className="w-full px-4 py-3.5 text-left focus-visible:-outline-offset-2 sm:px-5">
      <span className="flex items-baseline justify-between gap-3">
        <span className="text-[0.9375rem] font-semibold">{f.title} <span className="ml-1 text-xs font-normal whitespace-nowrap text-soft tabular-nums">{f.rule_id}</span></span>
        <span className="flex items-center gap-2 text-[0.8125rem]"><StatusLabel status={f.status} /><ChevronDown size={16} aria-hidden className={'text-soft transition-transform ' + (open ? 'rotate-180' : '')} /></span>
      </span>
      <span className="mt-1.5 flex flex-wrap gap-x-4 gap-y-1 text-xs text-soft">
        {f.severity && <Risk value={f.severity} />}<ConfidenceLevel value={f.confidence.level} />{f.requires_human_review && <Escalated />}
      </span>
      {!open && needsDecision(f, draft) && <span className="mt-1.5 flex flex-wrap gap-x-4 gap-y-1 text-xs">{draft && <DispositionLabel value={draft.disposition} />}<DecisionLabel value={session.decisions[f.id]} kept={!draft} /></span>}
    </button></h3>
    {open && <div id={'detail-' + f.id} className="appear space-y-4 px-4 pb-5 sm:px-5">
      <p>{f.explanation}</p>
      <dl className="grid grid-cols-[5.5rem_minmax(0,1fr)] gap-y-1">
        <dt className="text-soft">Policy</dt><dd>{parties(f.expected)}</dd>
        {f.observed && <><dt className="text-soft">Contract</dt><dd>{parties(f.observed)}</dd></>}
      </dl>
      {escalations.length > 0 && <div className="rounded-md bg-caution-tint px-3.5 py-3"><Items title="Why a person must review this" items={escalations} /></div>}
      {draft && <Suggestion item={draft} decision={session.decisions[f.id]} />}
      {needsDecision(f, draft) && <DecisionForm finding={f} draft={draft} session={session} update={update} />}
      {f.clause_id && <Block title={'Evidence ' + (f.evidence_status === 'none' ? 'not found' : f.evidence_status)}>
        {f.evidence.map(e => <blockquote key={e.quote} className="mt-1 font-doc text-base leading-6.5 wrap-anywhere">“{e.quote}”</blockquote>)}
        {f.text_status === 'proposed_final' && <p className="mt-1 text-caution">Based on unaccepted tracked changes.</p>}
        <Button variant="outline" className="mt-2.5" onClick={show}><LocateFixed />Show in contract</Button>
      </Block>}
      <details className="border-t border-line pt-1">
        <summary className="flex min-h-10 items-center gap-2 font-semibold text-plum">Reasoning and checks<ChevronDown size={16} aria-hidden className="chevron transition-transform" />
          {draft && draft.checks.length > 0 && <span className="ml-auto text-xs font-normal text-soft">{passed} of {draft.checks.length} checks passed</span>}</summary>
        <div className="space-y-4 pt-1">
          <Items title={{ high: 'High', medium: 'Medium', low: 'Low' }[f.confidence.level] + ' confidence because'} items={confidence.length ? confidence.map(r => r.message) : escalations} />
          {draft && draft.checks.length > 0 && <div><h5 className="mb-1 font-semibold">Automated checks</h5>
            <ul className="space-y-1.5">{draft.checks.map(c => <li key={c.code} className="grid grid-cols-[5.5rem_minmax(0,1fr)]">
              <span className={c.outcome === 'passed' ? 'text-soft' : c.outcome === 'failed' ? 'font-semibold text-risk' : 'font-semibold text-caution'}>{{ passed: 'Passed', failed: 'Failed', unverified: 'Open' }[c.outcome]}</span>
              <span className="text-soft">{c.message}</span></li>)}</ul></div>}
          {draft && <Items title="Assumptions" items={draft.assumptions} />}
        </div>
      </details>
    </div>}
  </li>
}

const filters: Array<[Status, string]> = [['VIOLATION', 'Violations'], ['NEEDS_REVIEW', 'Needs review'], ['COMPLIANT', 'Compliant'], ['NOT_APPLICABLE', 'Not applicable'], ['NOT_EVALUATED', 'Not evaluated']]
const suggestions: Record<Recommendation['disposition'], string> = {
  verified_suggestion: 'Verified suggestions', review_required: 'Needs further review', withheld: 'Wording withheld', clarification: 'Questions',
}

function List({ report, selected, choose, show, session, update }: SessionProps & {
  report: ReviewReport; selected: string | null; choose: (id: string | null) => void; show: (f: Finding, force?: boolean) => void
}) {
  const [status, setStatus] = useState<Status | ''>('')
  const [kind, setKind] = useState('')
  const [escalated, setEscalated] = useState(false)
  const [pending, setPending] = useState(false)
  const drafts = draftsOf(report)
  const t = tally(report, session.decisions)
  const all = [...report.findings].sort(byRisk)
  // A finding opened from the contract stays visible whatever the filters say.
  const visible = all.filter(f => f.id === selected || (!status || f.status === status)
    && (!kind || drafts.get(f.id)?.disposition === kind) && (!escalated || f.requires_human_review)
    && (!pending || (t.open.includes(f) && !session.decisions[f.id])))
  const at = visible.findIndex(f => f.id === selected)
  const step = (by: number) => { const next = visible[at + by]; if (next) { choose(next.id); show(next) } }
  const clear = () => { setStatus(''); setKind(''); setEscalated(false); setPending(false) }
  const chip = 'h-8 rounded-md border border-line px-2.5 text-xs font-semibold text-soft transition-colors hover:border-plum aria-pressed:border-plum aria-pressed:bg-plum aria-pressed:text-white'
  const notices = report.warnings.filter(w => ['instruction_like_text', 'possible_missed_clause'].includes(w.code))
  return <>
    <div className="flex items-center justify-between gap-2 border-b border-line py-1 pr-2 pl-4 text-sm sm:pl-5"><p role="status"><strong className="font-semibold">{t.total - t.pending} of {t.total}</strong> decided</p><UndoButton session={session} update={update} /></div>
    <div className="space-y-2.5 border-b border-line px-4 py-3 sm:px-5">
      <div role="group" aria-label="Filter by result" className="flex flex-wrap gap-1.5">
        <button className={chip} aria-pressed={!status} onClick={() => setStatus('')}>All {all.length}</button>
        {filters.map(([value, name]) => { const n = all.filter(f => f.status === value).length
          return n > 0 && <button key={value} className={chip} aria-pressed={status === value} onClick={() => setStatus(status === value ? '' : value)}>{name} {n}</button> })}
        <button className={chip} aria-pressed={escalated} onClick={() => setEscalated(!escalated)}>Escalated {all.filter(f => f.requires_human_review).length}</button>
        <button className={chip} aria-pressed={pending} onClick={() => setPending(!pending)}>Pending {t.pending}</button>
      </div>
      <div className="flex items-center gap-2">
        <select aria-label="Filter by suggestion" value={kind} onChange={e => setKind(e.target.value)} className="h-9 min-w-0 flex-1 rounded-md border border-line bg-paper px-2 text-sm">
          <option value="">Any suggestion</option>
          {(Object.keys(suggestions) as Array<keyof typeof suggestions>).map(k => <option key={k} value={k}>{suggestions[k]} ({report.recommendations.filter(r => r.disposition === k).length})</option>)}
        </select>
        <span role="status" className="text-xs text-soft tabular-nums">{visible.length} of {all.length}</span>
        <div className="flex"><Button variant="icon" className="size-9" aria-label="Previous finding" disabled={at < 1} onClick={() => step(-1)}><ChevronLeft /></Button>
          <Button variant="icon" className="size-9" aria-label="Next finding" disabled={at >= visible.length - 1} onClick={() => step(1)}><ChevronRight /></Button></div>
      </div>
    </div>
    {notices.length > 0 && <details open className="border-b border-line bg-caution-tint px-4 py-1 text-sm sm:px-5">
      <summary className="flex min-h-9 items-center justify-between font-semibold text-caution">Check these clauses ({notices.length})<ChevronDown size={16} className="chevron transition-transform" aria-hidden /></summary>
      <ul className="space-y-1.5 pb-3">{notices.map((w, i) => <li key={i}>{w.message}</li>)}</ul></details>}
    {visible.length ? <ul>{visible.map(f => <FindingRow key={f.id} session={session} update={update} finding={f} draft={drafts.get(f.id)} open={f.id === selected}
      toggle={() => { choose(f.id === selected ? null : f.id); if (f.id !== selected) show(f) }} show={() => show(f, true)} />)}</ul>
      : <div className="p-5"><EmptyState title={all.length ? 'No findings match' : 'No findings'}>
        {all.length ? <Button variant="outline" className="mt-3" onClick={clear}>Clear filters</Button> : 'No clause was matched to a policy. This is not a sign of compliance.'}</EmptyState></div>}
  </>
}

function Coverage({ report }: { report: ReviewReport }) {
  return <div className="px-4 py-4 text-sm sm:px-5">
    <p className="mb-2 text-soft">Every policy in the playbook, including those the contract may not address.</p>
    <ul className="divide-y divide-line">{report.coverage.map(c => <li key={c.rule_id} className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 py-3">
      <span className="font-medium">{c.title}</span>
      {c.state === 'evaluated' ? <span className="flex flex-wrap gap-x-3">{c.statuses.map((s, i) => <StatusLabel key={i} status={s} />)}</span>
        : <span className="text-caution">{c.state === 'no_clause_found' ? 'No clause found' : 'Unknown: parts were not read'}</span>}</li>)}</ul>
  </div>
}

function Activity({ report, rerun }: { report: ReviewReport; rerun: () => void }) {
  const calls = report.trace.flatMap(s => s.calls)
  const longest = Math.max(...report.trace.map(s => s.duration_ms), 1)
  return <div className="space-y-5 px-4 py-4 text-sm sm:px-5">
    <p className="text-soft">{report.model} · {calls.length} model calls · {calls.reduce((n, c) => n + c.prompt_tokens + c.completion_tokens, 0).toLocaleString()} tokens · Playbook {report.playbook_version}</p>
    <ol className="space-y-3">{report.trace.map(s => <li key={s.step}>
      <span className="flex justify-between gap-4"><span>{steps[s.step]}{s.status !== 'completed' && <strong className="font-semibold text-caution"> · {s.status}</strong>}</span>
        <span className="text-soft tabular-nums">{(s.duration_ms / 1000).toFixed(1)} s</span></span>
      <span aria-hidden className="mt-1.5 block h-1 rounded-[1px] bg-line/60"><span className="block h-full min-w-0.5 rounded-[1px] bg-plum" style={{ width: s.duration_ms / longest * 100 + '%' }} /></span></li>)}</ol>
    <div className="border-t border-line pt-4"><p className="mb-3 text-soft">A new review replaces these results and your decisions, and sends the contract’s text to Groq again.</p>
      <Button variant="outline" onClick={rerun}>Run again</Button></div>
  </div>
}

export function Findings(props: SessionProps & {
  report: ReviewReport; selected: string | null; choose: (id: string | null) => void; show: (f: Finding, force?: boolean) => void; rerun: () => void; pick: (id: string) => void
}) {
  const { report, session, update } = props
  const view = session.panel
  return <>
    <div className="px-4 pt-4 sm:px-5">
      {report.status === 'complete' && <p className="text-[0.9375rem] leading-6">{report.conclusion}</p>}
      <div role="group" aria-label="Review details" className="mt-2 -mb-px flex gap-4 sm:gap-5">{panels.map(v => <button key={v} aria-pressed={view === v} onClick={() => update({ panel: v })}
        className="h-11 border-b-2 border-transparent text-sm font-medium text-soft transition-colors hover:text-ink aria-pressed:border-plum aria-pressed:font-semibold aria-pressed:text-ink">{v}</button>)}</div>
    </div>
    <div className="border-t border-line">
      {view === 'Findings' ? <List {...props} /> : view === 'Decisions' ? <DecisionPanel {...props} /> : view === 'Coverage' ? <Coverage report={report} /> : <Activity report={report} rerun={props.rerun} />}
    </div>
    <p className="px-4 py-5 text-xs text-soft sm:px-5">{report.notice}</p>
  </>
}

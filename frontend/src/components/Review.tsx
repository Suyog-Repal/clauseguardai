import { useEffect, useRef, useState, type ReactNode } from 'react'
import { AlertTriangle, CheckCircle2, CircleHelp, CircleMinus, CircleX, LoaderCircle, Sparkles } from 'lucide-react'
import { listPlaybooks } from '../lib/playbooks'
import { reviewContract, steps, type Finding, type Progress, type Recommendation, type ReviewReport, type Status, type Step } from '../lib/reviews'
import { ErrorState } from './States'
import { Button } from './ui/button'

const statuses: Record<Status, { label: string; style: string; icon: typeof CircleX }> = {
  VIOLATION: { label: 'Violation', style: 'bg-red-100 text-red-800', icon: CircleX },
  NEEDS_REVIEW: { label: 'Needs review', style: 'bg-amber-100 text-amber-900', icon: CircleHelp },
  COMPLIANT: { label: 'Compliant', style: 'bg-emerald-100 text-emerald-900', icon: CheckCircle2 },
  NOT_APPLICABLE: { label: 'Not applicable', style: 'bg-slate-100 text-slate-700', icon: CircleMinus },
  NOT_EVALUATED: { label: 'Not evaluated', style: 'bg-slate-200 text-slate-800', icon: CircleMinus },
}
const kinds = { replacement: 'Proposed replacement', conditional: 'Conditional wording', clarification: 'Clarification needed' }
const dispositions = {
  verified_suggestion: { label: 'Verified suggestion', style: 'bg-emerald-100 text-emerald-900' },
  review_required: { label: 'Needs further review', style: 'bg-amber-100 text-amber-900' },
  withheld: { label: 'Wording withheld', style: 'bg-red-100 text-red-800' },
  clarification: { label: 'Question for a reviewer', style: 'bg-slate-200 text-slate-800' },
}
const confidences = {
  high: { label: 'High confidence', style: 'bg-emerald-100 text-emerald-900' },
  medium: { label: 'Medium confidence', style: 'bg-amber-100 text-amber-900' },
  low: { label: 'Low confidence', style: 'bg-red-100 text-red-800' },
}

function Badge({ className, children }: { className: string; children: ReactNode }) {
  return <span className={'inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-xs font-medium ' + className}>{children}</span>
}

function StatusBadge({ status }: { status: Status }) {
  const { label, style, icon: Icon } = statuses[status]
  return <Badge className={style}><Icon size={12} />{label}</Badge>
}

function Items({ title, items }: { title: string; items: string[] }) {
  return items.length > 0 && <div><h5 className="text-xs font-semibold text-slate-600">{title}</h5>
    <ul className="list-disc space-y-0.5 pl-5">{items.map((x, i) => <li key={i}>{x}</li>)}</ul></div>
}

function Draft({ item }: { item: Recommendation }) {
  const { label, style } = dispositions[item.disposition]
  const open = item.checks.filter(c => c.outcome !== 'passed' && c.message !== item.withheld_reason).map(c => c.message)
  return <div className="space-y-3 rounded-lg border border-slate-200 bg-slate-50 p-3 sm:p-4">
    <div className="flex flex-wrap items-center gap-2">
      <h4 className="font-semibold">{kinds[item.kind]}</h4>
      <Badge className={style}>{label}</Badge>
      {item.proposed_text && <Badge className="bg-blue-100 text-blue-900">Awaiting human approval</Badge>}
    </div>
    {item.disposition === 'verified_suggestion' && <p className="text-slate-600">This wording passed every automated check. It is a suggestion, not legal approval.</p>}
    {item.withheld_reason && <p><span className="font-medium">Why it was withheld: </span>{item.withheld_reason}</p>}
    <p>{item.explanation}</p>
    {item.original_text && <div><h5 className="text-xs font-semibold text-slate-600">Original wording</h5>
      <p className="whitespace-pre-wrap wrap-anywhere text-red-900">{item.original_text}</p></div>}
    {item.proposed_text && <div><h5 className="text-xs font-semibold text-slate-600">Proposed wording</h5>
      <p className="whitespace-pre-wrap wrap-anywhere text-emerald-900">{item.proposed_text}</p></div>}
    <p className="text-slate-600">{item.business_rationale}</p>
    <Items title="Open checks" items={open} />
    <Items title="Assumptions" items={item.assumptions} />
    <Items title="Unresolved" items={item.unresolved_issues} />
  </div>
}

function FindingRow({ finding: f, draft, show }: { finding: Finding; draft?: Recommendation; show: (id: string) => void }) {
  const confidence = confidences[f.confidence.level]
  const escalations = f.escalation_reasons.map(r => r.message)
  return <li className="space-y-3 border-t border-slate-200 p-4 text-sm first:border-t-0 sm:px-5">
    <div className="flex flex-wrap items-center gap-2">
      <span className="text-xs font-medium text-slate-600">{f.rule_id}</span>
      <h3 className="mr-auto font-semibold">{f.title}</h3>
      <StatusBadge status={f.status} />
      {f.severity && <Badge className="bg-slate-100 capitalize text-slate-700">{f.severity} severity</Badge>}
      <Badge className={confidence.style}>{confidence.label}</Badge>
      {f.requires_human_review && <Badge className="bg-amber-100 text-amber-900"><AlertTriangle size={12} />Escalated</Badge>}
    </div>
    <p>{f.explanation}</p>
    <dl className="grid gap-x-6 gap-y-1 text-slate-600 sm:grid-cols-2">
      <div><dt className="inline font-medium">Expected: </dt><dd className="inline">{f.expected}</dd></div>
      {f.observed && <div><dt className="inline font-medium">Found: </dt><dd className="inline">{f.observed}</dd></div>}
    </dl>
    {f.clause_id && <div className="text-slate-600">
      {f.evidence.slice(0, 1).map(e => <blockquote key={e.quote} className="border-l-2 border-slate-300 pl-3 wrap-anywhere">{e.quote}</blockquote>)}
      <p className="mt-1 text-xs">
        <button onClick={() => show(f.clause_id!)} className="font-medium text-blue-800 underline">Show clause</button>
        {' · '}Evidence {f.evidence_status === 'none' ? 'not found' : f.evidence_status}
        {f.text_status === 'proposed_final' && ' · Based on unaccepted tracked changes'}
      </p>
    </div>}
    <Items title="Why a person must review this" items={escalations} />
    <Items title="Confidence" items={f.confidence.reasons
      .filter(r => r.effect !== 'supports' || f.confidence.level === 'high').map(r => r.message).filter(m => !escalations.includes(m))} />
    {draft && <Draft item={draft} />}
  </li>
}

function Report({ report, show }: { report: ReviewReport; show: (id: string) => void }) {
  const drafts = new Map(report.recommendations.map(r => [r.finding_id, r]))
  const warnings = report.warnings.filter(w => ['instruction_like_text', 'possible_missed_clause'].includes(w.code))
  const calls = report.trace.flatMap(s => s.calls)
  return <div className="space-y-4">
    {report.status === 'incomplete' && <div role="alert" className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-900">
      <h3 className="font-semibold">This review is incomplete</h3>
      <p>{report.conclusion}</p>
      <ul className="mt-1 list-disc pl-5">{report.incomplete_reasons.map((r, i) => <li key={i}>{r.message}</li>)}</ul>
    </div>}
    {report.status === 'complete' && <p className="rounded-lg border border-slate-200 bg-white px-4 py-3 text-sm">{report.conclusion}</p>}
    {warnings.length > 0 && <div className="rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-950">
      <h3 className="font-semibold">Check these clauses</h3>
      <ul className="mt-1 list-disc pl-5">{warnings.map((w, i) => <li key={i}>{w.message} {w.clause_id &&
        <button onClick={() => show(w.clause_id!)} className="font-medium underline">Show clause</button>}</li>)}</ul>
    </div>}
    <section className="rounded-xl border border-slate-200 bg-white shadow-sm">
      <h3 className="border-b border-slate-200 px-4 py-3 text-sm font-semibold sm:px-5">Policy coverage</h3>
      <ul className="grid gap-x-6 gap-y-2 p-4 text-sm sm:grid-cols-2 sm:px-5">
        {report.coverage.map(c => <li key={c.rule_id} className="flex flex-wrap items-center justify-between gap-2">
          <span>{c.title}</span>
          {c.state === 'evaluated' ? <span className="flex flex-wrap gap-1">{c.statuses.map((s, i) => <StatusBadge key={i} status={s} />)}</span>
            : <Badge className="bg-slate-200 text-slate-800">{c.state === 'no_clause_found' ? 'No clause found' : 'Unknown'}</Badge>}
        </li>)}
      </ul>
    </section>
    <section className="rounded-xl border border-slate-200 bg-white shadow-sm">
      <h3 className="border-b border-slate-200 px-4 py-3 text-sm font-semibold sm:px-5">Findings</h3>
      <ul>{report.findings.map(f => <FindingRow key={f.id} finding={f} draft={drafts.get(f.id)} show={show} />)}</ul>
    </section>
    <details className="rounded-xl border border-slate-200 bg-white px-4 py-3 text-sm shadow-sm sm:px-5">
      <summary className="cursor-pointer font-semibold">Execution trace</summary>
      <p className="mt-2 text-slate-600">{report.model} · {calls.length} model calls · {calls.reduce((n, c) => n + c.prompt_tokens + c.completion_tokens, 0).toLocaleString()} tokens · Playbook {report.playbook_version}</p>
      <ol className="mt-2 divide-y divide-slate-100">{report.trace.map(s => <li key={s.step} className="flex flex-wrap justify-between gap-x-4 py-1.5">
        <span>{steps[s.step]}{s.status !== 'completed' && <span className="text-amber-800"> · {s.status}</span>}</span>
        <span className="text-slate-600 tabular-nums">{(s.duration_ms / 1000).toFixed(1)} s</span>
      </li>)}</ol>
    </details>
    <p className="text-sm text-slate-600">{report.notice}</p>
  </div>
}

export function Review({ file, show }: { file: File; show: (id: string) => void }) {
  const [progress, setProgress] = useState<Progress | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [report, setReport] = useState<ReviewReport | null>(null)
  const active = useRef<AbortController | null>(null)
  useEffect(() => () => active.current?.abort(), [])

  async function start() {
    const controller = new AbortController()
    active.current = controller
    setError(null)
    setReport(null)
    setProgress({ step: 'parse', completed: 0, total: 0 })
    try {
      const playbook = (await listPlaybooks(controller.signal))[0]
      if (!playbook) throw new Error('No playbook is configured.')
      const result = await reviewContract(file, playbook.id, controller.signal, setProgress)
      if (!controller.signal.aborted) setReport(result)
    } catch (err) {
      if (!controller.signal.aborted) setError(err instanceof Error ? err.message : 'The review failed.')
    } finally {
      if (active.current === controller) {
        active.current = null
        setProgress(null)
      }
    }
  }

  const names = Object.keys(steps) as Step[]
  return <section aria-label="AI review" className="space-y-4">
    <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm sm:px-5">
      <div className="flex flex-wrap items-center gap-x-6 gap-y-3">
        <div className="min-w-0 flex-1 basis-72 text-sm">
          <h2 className="font-semibold">AI review</h2>
          {progress ? <div role="status" className="mt-1 flex items-center gap-2 text-slate-600">
            <LoaderCircle size={16} className="shrink-0 motion-safe:animate-spin" />
            Step {names.indexOf(progress.step) + 1} of {names.length}: {steps[progress.step]}
            {progress.total > 1 && ` (${progress.completed} of ${progress.total})`}
          </div> : <p className="mt-1 text-slate-600">Starting a review sends this contract’s text to Groq, an external AI provider.
            Only continue if you are allowed to share it. ClauseGuard does not store the contract or the results.</p>}
        </div>
        {progress ? <Button variant="ghost" className="w-auto border border-slate-200 px-4" onClick={() => { active.current?.abort(); active.current = null; setProgress(null) }}>Cancel review</Button>
          : <Button onClick={start}><Sparkles />{report ? 'Run again' : error ? 'Try again' : 'Start AI review'}</Button>}
      </div>
      {progress && <p className="mt-2 text-xs text-slate-600">This can take a few minutes when the provider limits usage. Keep this page open.</p>}
    </div>
    {error && <ErrorState>{error}</ErrorState>}
    {report && <Report report={report} show={show} />}
  </section>
}

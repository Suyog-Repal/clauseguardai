import { useEffect, useRef, useState } from 'react'
import { AlertTriangle, Check, CircleAlert, Download, LoaderCircle, RefreshCw, X } from 'lucide-react'
import { flushSync } from 'react-dom'
import type { ParsedContract } from '../lib/api'
import { confirmLoss, hasWork } from '../lib/decisions'
import { fileSize } from '../lib/files'
import { listPlaybooks } from '../lib/playbooks'
import { byRisk, clauseTitle, scrollTo } from '../lib/redline'
import { reviewContract, steps, type Finding, type Progress, type Step } from '../lib/reviews'
import { noDecisions, type Session, type SessionProps } from '../lib/session'
import { ContractDocument } from './ContractDocument'
import { Findings } from './Findings'
import { ErrorState } from './States'
import { Button } from './ui/button'

function Outline({ parsed, session, current, jump }: { parsed: ParsedContract; session: Session; current?: string; jump: (id: string) => void }) {
  return <nav aria-label="Clause outline" className="relative hidden min-w-0 overflow-y-auto border-r border-line py-3 xl:block">
    <h2 className="px-4 pt-1 pb-2 text-sm font-semibold">Clauses</h2>
    {parsed.clauses.map((c, i) => {
      const found = session.report?.findings.filter(f => f.clause_id === c.id) ?? []
      const issue = found.some(f => f.status === 'VIOLATION') ? 'bg-risk' : found.some(f => f.status !== 'COMPLIANT') ? 'bg-caution' : 'bg-good'
      return <button key={c.id} id={'nav-' + c.id} onClick={() => jump(c.id)} aria-current={current === c.id ? 'true' : undefined}
        style={{ paddingLeft: 16 + Math.min(c.section.length, 4) * 12 }}
        className="flex min-h-9 w-full items-center gap-2.5 pr-3 text-left text-[0.8125rem] text-soft transition-colors hover:text-ink focus-visible:-outline-offset-2 aria-[current]:bg-tint aria-[current]:font-semibold aria-[current]:text-plum-dark">
        <span className="w-4 shrink-0 text-right text-xs tabular-nums">{i + 1}</span>
        <span className="truncate">{clauseTitle(c.text)}</span>
        {c.requires_human_review && <AlertTriangle role="img" aria-label="Human review required" size={14} className="ml-auto shrink-0 text-caution" />}
        {found.length > 0 && <span className={'ml-auto size-2 shrink-0 rounded-full ' + issue}><span className="sr-only">{found.length} findings</span></span>}
      </button>
    })}
  </nav>
}

function Elapsed() {
  const [seconds, setSeconds] = useState(0)
  useEffect(() => {
    const timer = setInterval(() => setSeconds(s => s + 1), 1000)
    return () => clearInterval(timer)
  }, [])
  return <span className="text-soft tabular-nums">{Math.floor(seconds / 60)}:{String(seconds % 60).padStart(2, '0')}</span>
}

function Running({ progress, cancel }: { progress: Progress; cancel: () => void }) {
  const names = Object.keys(steps) as Step[]
  const at = names.indexOf(progress.step)
  return <div className="p-4 text-sm sm:p-5">
    <div className="flex items-baseline justify-between"><h2 className="text-base font-semibold">Reviewing the contract</h2><Elapsed /></div>
    <p role="status" className="sr-only">Step {at + 1} of {names.length}: {steps[progress.step]}</p>
    <ol className="my-5">{names.map((s, i) => <li key={s} aria-current={i === at ? 'step' : undefined}
      className={'relative flex gap-3 pb-4 last:pb-0 ' + (i > at ? 'text-soft' : i === at ? 'font-semibold' : '')}>
      {i < names.length - 1 && <span aria-hidden className={'absolute top-5 left-2.25 h-full w-px ' + (i < at ? 'bg-plum' : 'bg-line')} />}
      <span aria-hidden className={'relative z-10 flex size-4.75 shrink-0 items-center justify-center rounded-full border transition-colors ' + (i < at ? 'border-plum bg-plum text-white' : i === at ? 'border-plum bg-paper text-plum' : 'border-line bg-ground')}>
        {i < at ? <Check size={11} strokeWidth={3} /> : i === at && <LoaderCircle size={13} className="motion-safe:animate-spin" />}</span>
      <span>{steps[s]}{i === at && progress.total > 1 && <span className="font-normal text-soft"> · {progress.completed} of {progress.total}</span>}</span>
    </li>)}</ol>
    <p className="mb-4 text-soft">This can take a few minutes when the provider limits usage. Keep this page open. You can read the contract meanwhile.</p>
    <Button variant="outline" onClick={cancel}><X />Cancel review</Button>
  </div>
}

function Start({ start, error }: { start: () => void; error: string | null }) {
  return <div className="space-y-4 p-4 text-sm sm:p-5">
    {error && <ErrorState title="The review did not finish">{error}</ErrorState>}
    <h2 className="text-base font-semibold">Compare with your playbook</h2>
    <p>ClauseGuard checks each clause against policy, then drafts replacement wording for a person to approve.</p>
    <p className="border-y border-line py-3 text-soft">Starting a review sends this contract’s text to Groq, an external AI provider.
      Only continue if you are allowed to share it. ClauseGuard does not store the contract or the results.</p>
    <Button className="w-full" onClick={start}>{error ? 'Try again' : 'Start AI review'}</Button>
  </div>
}

export function Workspace({ session, update, file, parsed, replace, reset }: SessionProps & {
  file: File; parsed: ParsedContract; replace: () => void; reset: () => void
}) {
  const { report, selected, tab } = session
  const { metadata, clauses, removed } = parsed
  const [current, setCurrent] = useState<string>()
  const [progress, setProgress] = useState<Progress | null>(null)
  const [error, setError] = useState<string | null>(null)
  const active = useRef<AbortController | null>(null)
  useEffect(() => () => active.current?.abort(), [])
  const unsaved = !!report || hasWork(session)
  useEffect(() => { // results and decisions live in this tab only
    if (!unsaved) return
    const warn = (e: BeforeUnloadEvent) => e.preventDefault()
    window.addEventListener('beforeunload', warn)
    return () => window.removeEventListener('beforeunload', warn)
  }, [unsaved])
  const flagged = clauses.filter(c => c.requires_human_review).length

  async function start() {
    if (!confirmLoss(session)) return
    const controller = new AbortController()
    active.current = controller
    setError(null)
    update({ report: null, selected: null, panel: 'Findings', tab: 'review', ...noDecisions })
    setProgress({ step: 'parse', completed: 0, total: 0 })
    try {
      const playbook = (await listPlaybooks(controller.signal))[0]
      if (!playbook) throw new Error('No playbook is configured.')
      const result = await reviewContract(file, playbook.id, controller.signal, setProgress)
      if (controller.signal.aborted) return
      const first = [...result.findings].sort(byRisk)[0]
      flushSync(() => update({ report: result, selected: first?.id ?? null }))
      if (first) follow(first)
    } catch (err) {
      if (!controller.signal.aborted) setError(err instanceof Error ? err.message : 'The review failed.')
    } finally {
      if (active.current === controller) {
        active.current = null
        setProgress(null)
      }
    }
  }
  function cancel() {
    active.current?.abort()
    active.current = null
    setProgress(null)
  }
  function jump(id: string) {
    flushSync(() => { setCurrent(id); update({ tab: 'contract' }) })
    scrollTo('text-' + id, 'start')
    document.getElementById('text-' + id)?.focus({ preventScroll: true })
  }
  /** On wide screens the contract follows the selected finding. On small ones it stays put. */
  function follow(f: Finding, force = false) {
    if (!f.clause_id || !(force || window.matchMedia('(min-width: 1024px)').matches)) return
    flushSync(() => { setCurrent(f.clause_id!); if (force) update({ tab: 'contract' }) })
    scrollTo(document.getElementById('mark-' + f.id) ? 'mark-' + f.id : 'text-' + f.clause_id)
  }
  function pick(id: string) {
    flushSync(() => { update({ selected: id, panel: 'Findings', tab: 'review' }); setCurrent(report?.findings.find(f => f.id === id)?.clause_id ?? current) })
    scrollTo('finding-' + id, 'start')
  }

  function openExport() {
    flushSync(() => update({ panel: 'Decisions', tab: 'review' }))
    scrollTo('reviewer')
  }

  return <div className="flex flex-col lg:h-full">
    <div className="flex flex-wrap items-center gap-x-4 gap-y-1 border-b border-line bg-paper px-4 py-2.5 sm:px-6">
      <div className="min-w-0 flex-1 basis-56">
        <h1 className="truncate text-lg font-semibold tracking-tight" title={metadata.filename}><bdi>{metadata.filename}</bdi></h1>
        <p className="flex flex-wrap gap-x-3 text-xs text-soft"><span>{metadata.clause_count} {metadata.clause_count === 1 ? 'clause' : 'clauses'} · {fileSize(metadata.size_bytes)}</span>
          {parsed.requires_human_review && <span className="flex items-center gap-1 font-semibold text-caution"><AlertTriangle size={13} aria-hidden />
            Human review required{flagged > 0 && ` · ${flagged} revised`}{removed.length > 0 && ` · ${removed.length} removed`}</span>}</p>
      </div>
      <div className="-mx-2 flex flex-wrap sm:mx-0">{report && <Button variant="outline" className="mx-2" onClick={openExport}><Download />Export</Button>}<Button variant="ghost" onClick={() => { if (confirmLoss(session)) replace() }}><RefreshCw />Replace document</Button><Button variant="ghost" onClick={() => { if (confirmLoss(session)) reset() }}>Start over</Button></div>
    </div>
    {report?.status === 'incomplete' && <div role="alert" className="border-b border-risk/25 bg-risk-tint px-4 py-3 text-sm text-risk sm:px-6">
      <p className="flex items-center gap-2 font-semibold"><CircleAlert size={16} aria-hidden />This review is incomplete</p>
      <p className="mt-0.5 text-ink">{report.conclusion}</p>
      <ul className="mt-1.5 list-disc space-y-0.5 pl-5 text-ink">{report.incomplete_reasons.map((r, i) => <li key={i}>{r.message}</li>)}</ul>
    </div>}
    <div role="group" aria-label="Workspace view" className="sticky top-14 z-20 grid grid-cols-2 border-b border-line bg-paper lg:hidden">
      {([['review', report ? `Findings (${report.findings.length})` : 'AI review'], ['contract', 'Contract']] as const).map(([id, name]) =>
        <button key={id} aria-pressed={tab === id} onClick={() => update({ tab: id })}
          className="h-12 border-b-2 border-transparent text-sm font-medium text-soft focus-visible:-outline-offset-2 aria-pressed:border-plum aria-pressed:font-semibold aria-pressed:text-ink">{name}</button>)}
    </div>
    <div className="lg:grid lg:min-h-0 lg:flex-1 lg:grid-cols-[minmax(0,1fr)_25rem] xl:grid-cols-[15rem_minmax(0,1fr)_27.5rem]">
      <Outline parsed={parsed} session={session} current={current} jump={jump} />
      <div className={'min-w-0 lg:grid lg:min-h-0 ' + (tab === 'contract' ? '' : 'max-lg:hidden')}>
        <ContractDocument parsed={parsed} report={report} decisions={session.decisions} selected={selected} current={current} jump={jump} pick={pick} /></div>
      <section aria-label="AI review" className={'relative min-w-0 border-line lg:overflow-y-auto lg:border-l ' + (tab === 'review' ? '' : 'max-lg:hidden')}>
        <p role="status" className="sr-only">{report && 'The review has finished.'}</p>
        {progress ? <Running progress={progress} cancel={cancel} />
          : report ? <Findings session={session} update={update} pick={pick} report={report} selected={selected} choose={id => update({ selected: id })} show={follow} rerun={start} />
            : <Start start={start} error={error} />}
      </section>
    </div>
  </div>
}

import { useEffect, useState } from 'react'
import { ArrowRight } from 'lucide-react'
import { label, listPlaybooks, type PlaybookSummary } from '../lib/playbooks'
import { byRisk } from '../lib/redline'
import type { Session } from '../lib/session'
import { Sheet, Skeleton } from './States'
import { Button } from './ui/button'
import { DispositionGuide, DispositionLabel, StatusLabel } from './ui/marks'

function Current({ session, openReview, openFinding }: { session: Session; openReview: () => void; openFinding: (id: string) => void }) {
  const { contract, report } = session
  if (!contract) return null
  const name = contract.parsed.metadata.filename
  if (!report) return <section>
    <h1 className="text-3xl font-semibold tracking-tight text-balance sm:text-4xl">Ready to review</h1>
    <p className="mt-3 max-w-prose text-soft wrap-anywhere">{name} is open with {contract.parsed.metadata.clause_count} clauses. It has no results yet.</p>
    <Button className="mt-6" onClick={openReview}>Open the workspace<ArrowRight /></Button>
  </section>
  const count = (n: number, one: string, many = one + 's') => [n, n === 1 ? one : many] as const
  const by = (d: string) => report.recommendations.filter(r => r.disposition === d).length
  const drafts = new Map(report.recommendations.map(r => [r.finding_id, r]))
  const first = [...report.findings].sort(byRisk).filter(f => f.status !== 'COMPLIANT' && f.status !== 'NOT_APPLICABLE' || f.requires_human_review)
  return <section>
    <p className="text-sm text-soft wrap-anywhere">{name}</p>
    <h1 className="mt-1 text-3xl font-semibold tracking-tight text-balance sm:text-4xl">{report.status === 'incomplete' ? 'This review is incomplete' : `${first.length} ${first.length === 1 ? 'result needs' : 'results need'} a decision`}</h1>
    <p className="mt-3 max-w-prose text-soft">{report.conclusion}</p>
    <dl className="mt-8 grid grid-cols-2 border-y border-line sm:grid-cols-4">
      {[count(report.findings.filter(f => f.status === 'VIOLATION').length, 'policy violation'), count(report.findings.filter(f => f.requires_human_review).length, 'escalated', 'escalated'),
        count(by('verified_suggestion'), 'verified suggestion'), count(by('review_required') + by('withheld') + by('clarification'), 'open or withheld', 'open or withheld')].map(([n, text], i) =>
        <div key={text} className={'flex flex-col-reverse py-5 pr-4 ' + (i % 2 ? 'border-l border-line pl-5 ' : i ? 'sm:border-l sm:border-line sm:pl-5 ' : '') + (i > 1 ? 'max-sm:border-t max-sm:border-line' : '')}><dt className="text-sm text-soft">{text}</dt><dd className="text-4xl font-semibold tracking-tight tabular-nums">{n}</dd></div>)}
    </dl>
    <h2 className="mt-10 mb-2 text-lg font-semibold">Start with these</h2>
    <ul className="divide-y divide-line border-y border-line">{first.map(f => <li key={f.id}><button onClick={() => openFinding(f.id)}
      className="group grid w-full gap-x-6 gap-y-1 py-3.5 text-left text-sm transition-colors hover:bg-paper sm:grid-cols-[1fr_8rem_13rem_1rem] sm:items-center">
      <span className="text-base font-semibold">{f.title}</span><StatusLabel status={f.status} />
      <span>{drafts.get(f.id) && <DispositionLabel value={drafts.get(f.id)!.disposition} />}</span>
      <ArrowRight size={16} aria-hidden className="text-soft transition-transform group-hover:translate-x-0.5 max-sm:hidden" /></button></li>)}</ul>
    <Button className="mt-6" onClick={openReview}>Open the workspace<ArrowRight /></Button>
  </section>
}

export function Overview({ session, openReview, openPlaybook, openFinding }: {
  session: Session; openReview: () => void; openPlaybook: () => void; openFinding: (id: string) => void
}) {
  const [book, setBook] = useState<PlaybookSummary | null | 'error'>(null)
  useEffect(() => {
    const controller = new AbortController()
    listPlaybooks(controller.signal).then(all => setBook(all[0] ?? 'error'), () => { if (!controller.signal.aborted) setBook('error') })
    return () => controller.abort()
  }, [])
  return <div className="appear">
    {session.contract ? <Current session={session} openReview={openReview} openFinding={openFinding} />
      : <section className="grid items-center gap-10 md:grid-cols-[1.1fr_1fr] lg:gap-20">
        <div><h1 className="text-3xl leading-[1.08] font-semibold tracking-tight text-balance sm:text-5xl">No contract is open</h1>
          <p className="mt-4 max-w-prose text-soft">Open a vendor contract to compare it with your playbook and draft redlines. It stays in this tab only, so closing or reloading the page clears it.</p>
          <Button className="mt-7" onClick={openReview}>Open a contract<ArrowRight /></Button></div>
        <Sheet className="mx-auto w-full max-w-sm rotate-1 max-md:hidden" />
      </section>}
    <div className="mt-14 grid gap-12 border-t border-line pt-10 lg:grid-cols-2 lg:gap-16">
      <section><h2 className="text-lg font-semibold">Policies in force</h2>
        {book === null ? <Skeleton rows={3} /> : book === 'error' ? <p className="mt-2 text-sm text-soft">The playbook could not be loaded. Open the Playbook page to try again.</p> : <>
          <p className="mt-1 text-sm text-soft">{book.name}, version {book.version}, with {book.rule_count} policies.</p>
          <ul className="my-4 grid grid-cols-2 gap-x-6 text-sm">{book.categories.map(c => <li key={c} className="border-t border-hair py-2.5">{label(c)}</li>)}</ul></>}
        <Button variant="outline" onClick={openPlaybook}>Open the playbook</Button></section>
      <section><h2 className="text-lg font-semibold">What each suggestion means</h2>
        <p className="mt-1 mb-2 text-sm text-soft">None of them is an approved change. A person decides.</p><DispositionGuide /></section>
    </div>
  </div>
}

import { useEffect, useState, type ReactNode } from 'react'
import { ChevronDown, RefreshCw, Search } from 'lucide-react'
import {
  conditionText, getPlaybook, label, listPlaybooks,
  type Playbook as PlaybookData, type PlaybookSummary, type Rule,
} from '../lib/playbooks'
import { EmptyState, ErrorState, Skeleton, Waking } from './States'
import { Button } from './ui/button'
import { Risk } from './ui/marks'

type State =
  | { status: 'loading' }
  | { status: 'error' }
  | { status: 'ready'; playbook: PlaybookData | null; all: PlaybookSummary[] }

function Detail({ title, children }: { title: string; children: ReactNode }) {
  return <div><h4 className="mb-1 font-semibold">{title}</h4><div className="text-soft">{children}</div></div>
}

function RuleRow({ rule }: { rule: Rule }) {
  const [open, setOpen] = useState(false)
  const defaults = rule.product_defaults
  return <li className={'border-b border-line transition-colors ' + (open ? 'bg-paper' : 'hover:bg-paper/70')}>
    <h3><button aria-expanded={open} aria-controls={'rule-' + rule.id} onClick={() => setOpen(!open)}
      className="grid w-full grid-cols-[minmax(0,1fr)_auto] items-center gap-x-6 gap-y-1 px-3 py-4 text-left text-sm md:grid-cols-[4rem_minmax(0,1.1fr)_minmax(0,1.3fr)_7rem_1rem] sm:px-4">
      <span className="text-xs text-soft tabular-nums max-md:order-1">{rule.id}</span>
      <span className="text-base font-semibold max-md:order-first">{rule.title}</span>
      <span className="text-soft max-md:order-2 max-md:col-span-2">{rule.conditions.map(c => c.type === 'boolean' ? c.label + (c.expected ? '' : ': no') : conditionText(c)).join(' · ')}</span>
      <span className="text-xs text-soft max-md:order-3"><Risk value={defaults.severity} /></span>
      <ChevronDown size={16} aria-hidden className={'text-soft transition-transform max-md:order-4 max-md:justify-self-end ' + (open ? 'rotate-180' : '')} />
    </button></h3>
    <div id={'rule-' + rule.id} hidden={!open} className="appear px-3 pt-1 pb-6 text-sm sm:px-4 md:pl-26">
      <div className="grid max-w-4xl gap-x-12 gap-y-5 md:grid-cols-2">
        <Detail title="Official requirement"><p className="text-ink">{rule.official.description}</p></Detail>
        <Detail title="Business rationale"><p>{rule.official.rationale}</p></Detail>
        <Detail title={rule.conditions.length > 1 ? 'Conditions (all must be met)' : 'Condition'}>
          <dl className="divide-y divide-hair border-y border-hair">
            {rule.conditions.map(c => <div key={c.id} className="flex flex-wrap justify-between gap-x-4 py-2">
              <dt>{c.label}</dt><dd className="font-semibold text-ink">{conditionText(c)}</dd>
            </div>)}
          </dl>
          {rule.applies_when && <p className="mt-1.5">Applies when: {rule.applies_when.label}</p>}
          <p className="mt-1.5">{rule.evaluation_type === 'semantic' ? 'AI reads the meaning. Code applies the policy.' : 'Code compares the stated terms with the policy.'}</p>
        </Detail>
        <Detail title="Official escalation"><p>{rule.official.escalation_required
          ? 'Required for any deviation.' : 'Not specified by the official policy.'}</p></Detail>
        <div className="md:col-span-2"><Detail title="ClauseGuard defaults">
          <p>{defaults.guidance}</p>
          <ul className="mt-1.5 list-disc space-y-1 pl-4.5 marker:text-line">
            <li>{rule.official.escalation_required || defaults.escalate_violations
              ? 'Violations go to human review.' : 'Clear violations are not escalated automatically.'}</li>
            <li>Low-confidence results go to human review. Confidence comes from evidence checks, not the AI’s own score.</li>
            {defaults.review_checks.map(c => <li key={c.id}>Also checked: {c.label.charAt(0).toLowerCase() + c.label.slice(1)}.</li>)}
          </ul>
        </Detail></div>
      </div>
    </div>
  </li>
}

export function Playbook() {
  const [selected, setSelected] = useState<string | null>(null)
  const [attempt, setAttempt] = useState(0)
  const [state, setState] = useState<State>({ status: 'loading' })
  const [query, setQuery] = useState('')
  const [category, setCategory] = useState('')

  useEffect(() => {
    const controller = new AbortController()
    let active = true
    async function load(): Promise<State> {
      const all = await listPlaybooks(controller.signal)
      const id = selected ?? all[0]?.id
      return { status: 'ready', all, playbook: id ? await getPlaybook(id, controller.signal) : null }
    }
    load().then(next => { if (active) setState(next) }, () => { if (active) setState({ status: 'error' }) })
    return () => { active = false; controller.abort() }
  }, [selected, attempt])

  if (state.status === 'loading') return <div><h1 className="text-3xl font-semibold tracking-tight">Playbook</h1>
    <p role="status" className="mt-3 mb-4 text-sm text-soft">Loading playbook <Waking /></p><Skeleton rows={7} /></div>
  if (state.status === 'error') return <div className="mx-auto flex max-w-md flex-col items-start gap-4 py-10">
    <h1 className="text-3xl font-semibold tracking-tight">Playbook</h1>
    <ErrorState>The playbook could not be loaded.</ErrorState>
    <Button onClick={() => { setState({ status: 'loading' }); setAttempt(attempt + 1) }}><RefreshCw />Try again</Button>
  </div>
  const { playbook, all } = state
  if (!playbook) return <EmptyState>No playbooks are configured.</EmptyState>

  const categories = [...new Set(playbook.rules.map(r => r.category))]
  const needle = query.trim().toLowerCase()
  const rules = playbook.rules.filter(r => (!category || r.category === category) &&
    [r.id, r.title, label(r.category), r.official.description, r.official.rationale, r.product_defaults.guidance,
      ...r.conditions.map(c => c.label)].join('\n').toLowerCase().includes(needle))
  const clear = () => { setQuery(''); setCategory('') }

  return <div className="appear">
    <div className="flex flex-wrap items-end justify-between gap-x-10 gap-y-4">
      <div className="min-w-0"><h1 className="text-3xl leading-tight font-semibold tracking-tight text-balance sm:text-4xl">{playbook.name}</h1>
        <p className="mt-3 max-w-prose text-soft">{playbook.description}</p>
        <p className="mt-2 text-sm text-soft">Version {playbook.version} · {playbook.rules.length} {playbook.rules.length === 1 ? 'policy' : 'policies'} · Read-only</p></div>
      {all.length > 1 && <select aria-label="Playbook" value={playbook.id}
        onChange={e => { clear(); setState({ status: 'loading' }); setSelected(e.target.value) }}
        className="h-10 max-w-full rounded-md border border-line bg-paper px-3 text-sm">
        {all.map(p => <option key={p.id} value={p.id}>{p.name}</option>)}
      </select>}
    </div>
    <div className="mt-8 flex flex-col gap-2 sm:flex-row">
      <label className="relative flex-1">
        <span className="sr-only">Search policies</span>
        <Search size={16} className="absolute top-3 left-3 text-soft" aria-hidden />
        <input type="search" value={query} onChange={e => setQuery(e.target.value)} placeholder="Search policies"
          className="h-10 w-full rounded-md border border-line bg-paper pr-3 pl-9 text-base sm:text-sm" />
      </label>
      <select aria-label="Category" value={category} onChange={e => setCategory(e.target.value)}
        className="h-10 rounded-md border border-line bg-paper px-3 text-sm">
        <option value="">All categories</option>
        {categories.map(c => <option key={c} value={c}>{label(c)}</option>)}
      </select>
    </div>
    <p role="status" className="mt-3 mb-4 text-xs text-soft">Showing {rules.length} of {playbook.rules.length}. Risk levels are ClauseGuard defaults, not official policy.</p>
    {rules.length ? <ul className="border-t border-line">{rules.map(r => <RuleRow key={playbook.id + r.id} rule={r} />)}</ul>
      : <EmptyState title="No policies match these filters"><Button variant="outline" className="mt-3" onClick={clear}>Clear filters</Button></EmptyState>}
  </div>
}

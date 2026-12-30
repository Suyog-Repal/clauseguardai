import { useEffect, useState, type ReactNode } from 'react'
import { BookOpen, Calculator, ChevronDown, LoaderCircle, LockKeyhole, RefreshCw, Scale, Search } from 'lucide-react'
import {
  conditionText, getPlaybook, label, listPlaybooks,
  type Playbook as PlaybookData, type PlaybookSummary, type Rule,
} from '../lib/playbooks'
import { EmptyState, ErrorState } from './States'
import { Button } from './ui/button'

type State =
  | { status: 'loading' }
  | { status: 'error' }
  | { status: 'ready'; playbook: PlaybookData | null; all: PlaybookSummary[] }

const severity: Record<Rule['product_defaults']['severity'], string> = {
  low: 'bg-slate-100 text-slate-700',
  medium: 'bg-amber-100 text-amber-900',
  high: 'bg-red-100 text-red-800',
  critical: 'bg-red-700 text-white',
}

function Badge({ className, children }: { className: string; children: ReactNode }) {
  return <span className={'inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-xs font-medium whitespace-nowrap ' + className}>{children}</span>
}

function Evaluation({ type }: { type: Rule['evaluation_type'] }) {
  return type === 'semantic'
    ? <Badge className="bg-violet-100 text-violet-900"><Scale size={12} />Semantic</Badge>
    : <Badge className="bg-blue-100 text-blue-900"><Calculator size={12} />Deterministic</Badge>
}

function Detail({ title, children }: { title: string; children: ReactNode }) {
  return <div><h4 className="mb-1 text-xs font-semibold text-slate-600">{title}</h4>{children}</div>
}

function RuleRow({ rule }: { rule: Rule }) {
  const [open, setOpen] = useState(false)
  const defaults = rule.product_defaults
  return <li className="border-t border-slate-200 first:border-t-0">
    <h3><button aria-expanded={open} aria-controls={'rule-' + rule.id} onClick={() => setOpen(!open)}
      className="flex w-full flex-wrap items-center gap-x-3 gap-y-2 px-4 py-3 text-left hover:bg-slate-50 sm:flex-nowrap sm:px-5">
      <span className="w-14 shrink-0 text-xs font-medium text-slate-600 tabular-nums">{rule.id}</span>
      <span className="min-w-0 flex-1 text-sm font-semibold">{rule.title}</span>
      <ChevronDown size={16} className={'shrink-0 text-slate-500 transition-transform sm:order-last ' + (open ? 'rotate-180' : '')} />
      <span className="flex w-full flex-wrap gap-1.5 sm:w-auto">
        <Evaluation type={rule.evaluation_type} />
        <Badge className={severity[defaults.severity]}>{label(defaults.severity)} severity</Badge>
      </span>
    </button></h3>
    <div id={'rule-' + rule.id} hidden={!open} className="space-y-4 border-t border-slate-100 bg-slate-50 px-4 py-4 text-sm sm:px-5">
      <div className="grid gap-4 md:grid-cols-2">
        <Detail title="Official requirement"><p>{rule.official.description}</p></Detail>
        <Detail title="Business rationale"><p>{rule.official.rationale}</p></Detail>
      </div>
      <Detail title={rule.conditions.length > 1 ? 'Conditions (all must be met)' : 'Condition'}>
        <dl className="divide-y divide-slate-200 rounded-lg border border-slate-200 bg-white">
          {rule.conditions.map(c => <div key={c.id} className="flex flex-wrap justify-between gap-x-4 gap-y-1 px-3 py-2">
            <dt>{c.label}</dt><dd className="font-semibold">{conditionText(c)}</dd>
          </div>)}
        </dl>
        {rule.applies_when && <p className="mt-1.5 text-slate-600">Applies when: {rule.applies_when.label}</p>}
      </Detail>
      <div className="grid gap-4 md:grid-cols-2">
        <Detail title="Official escalation"><p>{rule.official.escalation_required
          ? 'Required for any deviation.' : 'Not specified by the official policy.'}</p></Detail>
        <Detail title="ClauseGuard defaults">
          <p>{defaults.guidance}</p>
          <ul className="mt-1.5 list-disc space-y-1 pl-5 text-slate-600">
            <li>{rule.official.escalation_required || defaults.escalate_violations
              ? 'Violations go to human review.' : 'Clear violations are not escalated automatically.'}</li>
            <li>Extraction confidence below {Math.round(defaults.min_extraction_confidence * 100)}% goes to human review.</li>
            {defaults.review_checks.map(c => <li key={c.id}>Also checked: {c.label.charAt(0).toLowerCase() + c.label.slice(1)}.</li>)}
          </ul>
        </Detail>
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
    const timer = setTimeout(() => controller.abort(), 15000)
    let active = true
    async function load(): Promise<State> {
      const all = await listPlaybooks(controller.signal)
      const id = selected ?? all[0]?.id
      return { status: 'ready', all, playbook: id ? await getPlaybook(id, controller.signal) : null }
    }
    load().then(next => { if (active) setState(next) }, () => { if (active) setState({ status: 'error' }) })
      .finally(() => clearTimeout(timer))
    return () => { active = false; clearTimeout(timer); controller.abort() }
  }, [selected, attempt])

  if (state.status === 'loading') return <EmptyState>
    <span role="status" className="flex items-center gap-2"><LoaderCircle size={16} className="motion-safe:animate-spin" />Loading playbook</span>
  </EmptyState>
  if (state.status === 'error') return <EmptyState><div className="flex flex-col items-center gap-3">
    <ErrorState>The playbook could not be loaded.</ErrorState>
    <Button onClick={() => { setState({ status: 'loading' }); setAttempt(attempt + 1) }}><RefreshCw />Try again</Button>
  </div></EmptyState>
  const { playbook, all } = state
  if (!playbook) return <EmptyState>No playbooks are configured.</EmptyState>

  const categories = [...new Set(playbook.rules.map(r => r.category))]
  const needle = query.trim().toLowerCase()
  const rules = playbook.rules.filter(r => (!category || r.category === category) &&
    [r.id, r.title, label(r.category), r.official.description, r.official.rationale, r.product_defaults.guidance,
      ...r.conditions.map(c => c.label)].join('\n').toLowerCase().includes(needle))
  const clear = () => { setQuery(''); setCategory('') }

  return <div className="space-y-4">
    <section className="flex flex-wrap items-start gap-3 rounded-xl border border-slate-200 bg-white p-4 shadow-sm sm:px-5">
      <BookOpen className="mt-0.5 shrink-0 text-blue-700" />
      <div className="min-w-0 flex-1 basis-64">
        <h2 className="font-semibold">{playbook.name}</h2>
        <p className="mt-1 text-sm text-slate-600">{playbook.description}</p>
        <div className="mt-2 flex flex-wrap items-center gap-2">
          <Badge className="bg-slate-100 text-slate-700">Version {playbook.version}</Badge>
          <Badge className="bg-slate-100 text-slate-700">{playbook.rules.length} {playbook.rules.length === 1 ? 'policy' : 'policies'}</Badge>
          <Badge className="bg-slate-100 text-slate-700"><LockKeyhole size={12} />Read-only</Badge>
        </div>
      </div>
      {all.length > 1 && <select aria-label="Playbook" value={playbook.id}
        onChange={e => { clear(); setState({ status: 'loading' }); setSelected(e.target.value) }}
        className="h-10 max-w-full rounded-lg border border-slate-300 bg-white px-3 text-sm">
        {all.map(p => <option key={p.id} value={p.id}>{p.name}</option>)}
      </select>}
    </section>
    <div className="flex flex-col gap-3 sm:flex-row">
      <label className="relative flex-1">
        <span className="sr-only">Search policies</span>
        <Search size={16} className="absolute top-3 left-3 text-slate-500" />
        <input type="search" value={query} onChange={e => setQuery(e.target.value)} placeholder="Search policies"
          className="h-10 w-full rounded-lg border border-slate-300 bg-white pr-3 pl-9 text-sm" />
      </label>
      <select aria-label="Category" value={category} onChange={e => setCategory(e.target.value)}
        className="h-10 rounded-lg border border-slate-300 bg-white px-3 text-sm">
        <option value="">All categories</option>
        {categories.map(c => <option key={c} value={c}>{label(c)}</option>)}
      </select>
    </div>
    <p role="status" className="text-xs text-slate-600">Showing {rules.length} of {playbook.rules.length}. Severity levels are ClauseGuard defaults, not official policy.</p>
    {rules.length ? <ul className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
      {rules.map(r => <RuleRow key={playbook.id + r.id} rule={r} />)}
    </ul> : <EmptyState><div className="flex flex-wrap items-center justify-between gap-3">
      No policies match these filters.<Button variant="ghost" className="w-auto px-3" onClick={clear}>Clear filters</Button>
    </div></EmptyState>}
  </div>
}

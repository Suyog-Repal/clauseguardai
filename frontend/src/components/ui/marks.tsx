import { AlertTriangle, CheckCircle2, CircleHelp, CircleMinus, CircleDashed, CircleX, Clock, MessageCircleQuestion, PencilLine, ShieldCheck, ShieldX, TriangleAlert, UserRoundCheck, UserRoundX } from 'lucide-react'
import type { Action, Decision } from '../../lib/decisions'
import type { Confidence, Finding, Recommendation, Status } from '../../lib/reviews'
import { diffWords } from '../../lib/redline'

const statuses: Record<Status, { label: string; tone: string; icon: typeof CircleX }> = {
  VIOLATION: { label: 'Violation', tone: 'text-risk', icon: CircleX },
  NEEDS_REVIEW: { label: 'Needs review', tone: 'text-caution', icon: CircleHelp },
  COMPLIANT: { label: 'Compliant', tone: 'text-good', icon: CheckCircle2 },
  NOT_APPLICABLE: { label: 'Not applicable', tone: 'text-soft', icon: CircleMinus },
  NOT_EVALUATED: { label: 'Not evaluated', tone: 'text-soft', icon: CircleMinus },
}
export function StatusLabel({ status }: { status: Status }) {
  const { label, tone, icon: Icon } = statuses[status]
  return <span className={'inline-flex items-center gap-1.5 font-semibold whitespace-nowrap ' + tone}><Icon size={15} aria-hidden />{label}</span>
}

// Plum, not green: a passed check is not an approval.
const dispositions: Record<Recommendation['disposition'], { label: string; tone: string; icon: typeof CircleX; note: string }> = {
  verified_suggestion: { label: 'Verified suggestion', tone: 'text-plum', icon: ShieldCheck, note: 'Passed every automated check. Not legal approval.' },
  review_required: { label: 'Needs further review', tone: 'text-caution', icon: AlertTriangle, note: 'Usable wording with open points to settle.' },
  withheld: { label: 'Wording withheld', tone: 'text-risk', icon: ShieldX, note: 'Drafted, but unsafe or impossible to verify.' },
  clarification: { label: 'Question for a reviewer', tone: 'text-soft', icon: MessageCircleQuestion, note: 'No wording drafted. An answer is needed first.' },
}
export function DispositionLabel({ value }: { value: Recommendation['disposition'] }) {
  const { label, tone, icon: Icon } = dispositions[value]
  return <span className={'inline-flex items-center gap-1.5 font-semibold ' + tone}><Icon size={15} className="shrink-0" aria-hidden />{label}</span>
}
export function DispositionGuide() {
  return <dl className="divide-y divide-hair">{(Object.keys(dispositions) as Recommendation['disposition'][]).map(k =>
    <div key={k} className="grid gap-x-6 gap-y-0.5 py-3 sm:grid-cols-[14rem_1fr]">
      <dt className="text-sm"><DispositionLabel value={k} /></dt><dd className="text-sm text-soft">{dispositions[k].note}</dd>
    </div>)}</dl>
}

const actions: Record<Action, { label: string; tone: string; icon: typeof CircleX }> = {
  accept: { label: 'Accepted', tone: 'text-ink', icon: UserRoundCheck },
  edit: { label: 'Accepted with edits', tone: 'text-ink', icon: PencilLine },
  reject: { label: 'Rejected', tone: 'text-ink', icon: UserRoundX },
  defer: { label: 'Deferred', tone: 'text-caution', icon: Clock },
}
export function DecisionLabel({ value, kept = false }: { value?: Decision; kept?: boolean }) {
  const { label, tone, icon: Icon } = value ? actions[value.action] : { label: 'Pending', tone: 'text-soft', icon: CircleDashed }
  return <span className={'inline-flex items-center gap-1.5 text-[0.8125rem] font-semibold whitespace-nowrap ' + tone}><Icon size={15} aria-hidden />{kept && value?.action === 'reject' ? 'Kept as is' : label}</span>
}

export function Escalated() {
  return <span className="inline-flex items-center gap-1.5 whitespace-nowrap"><TriangleAlert size={15} aria-hidden />Escalated</span>
}

function Meter({ value, of, label }: { value: number; of: number; label: string }) {
  return <span className="inline-flex items-center gap-1.5 whitespace-nowrap">
    <span aria-hidden className="flex items-end gap-0.5">{Array.from({ length: of }, (_, i) =>
      <span key={i} style={{ height: 5 + i * 2.5 }} className={'w-1 rounded-[1px] ' + (i < value ? 'bg-current' : 'bg-line')} />)}</span>{label}
  </span>
}
const severities = { low: 1, medium: 2, high: 3, critical: 4 }
const levels = { low: 1, medium: 2, high: 3 }
const title = (s: string) => s.charAt(0).toUpperCase() + s.slice(1)
export function Risk({ value }: { value: NonNullable<Finding['severity']> }) {
  return <Meter value={severities[value]} of={4} label={title(value) + ' risk'} />
}
export function ConfidenceLevel({ value }: { value: Confidence['level'] }) {
  return <Meter value={levels[value]} of={3} label={title(value) + ' confidence'} />
}

const split = (text: string) => { const words = text.trimEnd(); return [words, text.slice(words.length)] as const }
const deleted = 'text-risk decoration-risk/70 line-through'
const inserted = 'bg-tint text-plum-dark decoration-plum underline'
/** Changed words only. `show` limits it to one side of the change. */
export function Diff({ before, after, show = 'both' }: { before: string; after: string; show?: 'both' | 'before' | 'after' }) {
  return <>{diffWords(before, after).map((p, i) => {
    if (p.kind === 'same') return <span key={i}>{p.text}</span>
    if (p.kind === (show === 'after' ? 'del' : show === 'before' ? 'ins' : null)) return null
    const [words, space] = split(p.text) // keep rules off trailing spaces
    return <span key={i}>{p.kind === 'del' ? <del className={deleted}>{words}</del> : <ins className={inserted}>{words}</ins>}{space || (show === 'both' && p.kind === 'del' ? ' ' : '')}</span>
  })}</>
}

import { useId, useRef, useState } from 'react'
import { Check, Clock, Pencil, X } from 'lucide-react'
import { acceptBlock, approved, conflict, decide, tidy, without, wordingError } from '../lib/decisions'
import type { Finding, Recommendation } from '../lib/reviews'
import type { SessionProps } from '../lib/session'
import { Button } from './ui/button'
import { DecisionLabel } from './ui/marks'

/** The reviewer's own choice. Nothing here is filled in by the AI. */
export function DecisionForm({ finding: f, draft, session, update }: SessionProps & { finding: Finding; draft?: Recommendation }) {
  const id = useId()
  const [problem, setProblem] = useState<string | null>(null)
  const edit = useRef<HTMLButtonElement>(null)
  const decision = session.decisions[f.id]
  const text = session.drafts[f.id]
  const editing = text !== undefined
  const blocked = draft ? acceptBlock(draft) : null
  const clash = session.report && conflict(session.report, session.decisions, f.id, session.contract?.parsed.clauses.find(c => c.id === f.clause_id)?.text)
  const setText = (value?: string) => value === undefined ? without(session.drafts, f.id) : { ...session.drafts, [f.id]: value }
  const act = (action: 'accept' | 'reject' | 'defer') => {
    setProblem(null)
    update({ ...decide(session, f.id, decision?.action === action ? null : { action }), drafts: setText() })
  }
  function close() {
    setProblem(null)
    update({ drafts: setText() })
    edit.current?.focus()
  }
  function save() {
    const error = wordingError(text ?? '', draft?.original_text ?? '')
    setProblem(error)
    if (error) return
    update({ ...decide(session, f.id, { action: 'edit', text: tidy(text ?? '') }), drafts: setText() })
    edit.current?.focus()
  }
  const choice = 'aria-pressed:border-plum aria-pressed:bg-plum aria-pressed:text-white'
  return <section aria-label={'Your decision on ' + f.title} className="space-y-3 rounded-md border border-line bg-ground/60 p-3.5">
    <div className="flex flex-wrap items-center justify-between gap-2"><h4 className="font-semibold">Your decision</h4><span role="status"><DecisionLabel value={decision} kept={!draft} /></span></div>
    <div role="group" aria-label="Decision" className="grid grid-cols-2 gap-2">
      {draft && <Button variant="outline" className={choice} aria-pressed={decision?.action === 'accept'} disabled={!!blocked} aria-describedby={blocked ? id + '-why' : undefined} onClick={() => act('accept')}><Check />Accept</Button>}
      {draft?.original_text && <Button ref={edit} variant="outline" className={choice} aria-pressed={decision?.action === 'edit'} aria-expanded={editing}
        onClick={() => editing ? close() : update({ drafts: setText(decision?.text ?? draft.proposed_text ?? draft.original_text ?? '') })}><Pencil />Edit</Button>}
      <Button variant="outline" className={choice} aria-pressed={decision?.action === 'reject'} onClick={() => act('reject')}><X />{draft ? 'Reject' : 'Keep as is'}</Button>
      <Button variant="outline" className={choice} aria-pressed={decision?.action === 'defer'} onClick={() => act('defer')}><Clock />Defer</Button>
    </div>
    {blocked && !approved(decision) && <p id={id + '-why'} className="text-xs text-soft">{blocked}{draft?.original_text && !draft.proposed_text && ' You can write your own with Edit.'}</p>}
    {editing && <div>
      <label htmlFor={id + '-text'} className="mb-1 block text-xs font-semibold text-soft">Replacement for the original wording</label>
      <textarea id={id + '-text'} autoFocus rows={6} maxLength={20000} value={text} aria-invalid={!!problem} aria-describedby={id + '-help'}
        onChange={e => { setProblem(null); update({ drafts: setText(e.target.value) }) }} className="w-full rounded-md border border-line bg-paper p-2.5 font-doc text-base leading-6.5" />
      <p id={id + '-help'} className="text-xs text-soft">{problem ? <span role="alert" className="font-semibold text-risk">{problem}</span> : 'ClauseGuard does not check your wording against the policy.'}</p>
      <div className="mt-2 flex gap-2"><Button onClick={save}>Save and accept</Button><Button variant="ghost" onClick={close}>Cancel</Button></div>
    </div>}
    {clash && <p role="alert" className="rounded-md bg-caution-tint px-3 py-2 text-caution"><strong className="font-semibold">Conflicting edits.</strong> This changes the same words as “{clash.title}”. The revised contract will include neither until you keep only one.</p>}
    <div><label htmlFor={id + '-note'} className="mb-1 block text-xs font-semibold text-soft">Note (optional)</label>
      <textarea id={id + '-note'} rows={2} maxLength={4000} value={session.notes[f.id] ?? ''} onChange={e => update({ notes: { ...session.notes, [f.id]: e.target.value } })}
        className="w-full rounded-md border border-line bg-paper p-2.5" /></div>
  </section>
}

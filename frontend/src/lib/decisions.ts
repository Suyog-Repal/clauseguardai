import { locate } from './redline'
import type { Finding, Recommendation, ReviewReport } from './reviews'
import type { Session } from './session'

export type Action = 'accept' | 'edit' | 'reject' | 'defer'
/** What a person decided. Never derived from the AI's recommendation. */
export interface Decision { action: Action; text?: string; at: string }
export type Decisions = Record<string, Decision>

export const draftsOf = (report: ReviewReport) => new Map(report.recommendations.map(r => [r.finding_id, r]))
export const approved = (d?: Decision) => d?.action === 'accept' || d?.action === 'edit'
export const needsDecision = (f: Finding, draft?: Recommendation) =>
  !!draft || f.requires_human_review || f.status === 'VIOLATION' || f.status === 'NEEDS_REVIEW'

// Same rule as the server, which checks again before exporting.
const blanks = (text: string) => text.match(/\[[^\]]+\]|_{3,}|<[^<>]{2,60}>|\bT\.?B\.?[DC]\b|\bto be (?:determined|confirmed|agreed)\b|\bX{2,}\b/gi) ?? []
const unfilled = (text: string, original: string) => blanks(text).some(b => !original.includes(b))

/** Why the suggested wording cannot be accepted, or null when it can. */
export function acceptBlock(draft: Recommendation): string | null {
  if (!draft.proposed_text || !['verified_suggestion', 'review_required'].includes(draft.disposition)) return 'There is no suggested wording to accept.'
  return unfilled(draft.proposed_text, draft.original_text ?? '') ? 'The suggestion has a blank to fill in. Edit it first.' : null
}

export const tidy = (text: string) => text.replace(/\s*[\r\n\t]+\s*/g, ' ').trim()
export function wordingError(text: string, original: string): string | null {
  const value = tidy(text)
  if (!value) return 'Enter the wording to use.'
  if (value === original.trim()) return 'This is the same as the original wording.'
  return unfilled(value, original) ? 'Fill in the blank before saving.' : null
}

/** Another approved change that claims the same words. */
export function conflict(report: ReviewReport, decisions: Decisions, id: string, clause?: string): Finding | null {
  const drafts = draftsOf(report)
  const mine = drafts.get(id)
  if (!clause || !mine?.original_text || !approved(decisions[id])) return null
  const span = locate(clause, mine.original_text)
  return report.findings.find(f => {
    const other = drafts.get(f.id)
    if (f.id === id || other?.clause_id !== mine.clause_id || !other.original_text || !approved(decisions[f.id])) return false
    const theirs = locate(clause, other.original_text)
    return !!span && !!theirs && span[0] < theirs[1] && theirs[0] < span[1]
  }) ?? null
}

export function tally(report: ReviewReport, decisions: Decisions) {
  const drafts = draftsOf(report)
  const open = report.findings.filter(f => needsDecision(f, drafts.get(f.id)))
  const count = (action?: Action) => open.filter(f => decisions[f.id]?.action === action).length
  const kept = open.filter(f => decisions[f.id]?.action === 'reject' && !drafts.has(f.id)).length
  return { open, total: open.length, accepted: count('accept'), edited: count('edit'), rejected: count('reject') - kept, kept,
    deferred: count('defer'), pending: count(), escalated: report.findings.filter(f => f.requires_human_review).length }
}

export const without = <T>(all: Record<string, T>, id: string): Record<string, T> => Object.fromEntries(Object.entries(all).filter(([key]) => key !== id))

export function decide(session: Session, id: string, next: Omit<Decision, 'at'> | null): Partial<Session> {
  const before = session.decisions[id], rest = without(session.decisions, id)
  return { decisions: next ? { ...rest, [id]: { ...next, at: new Date().toISOString() } } : rest, history: [...session.history, { id, before }] }
}
export function undo(session: Session): Partial<Session> {
  const last = session.history.at(-1)
  if (!last) return {}
  const rest = without(session.decisions, last.id)
  return { decisions: last.before ? { ...rest, [last.id]: last.before } : rest, history: session.history.slice(0, -1) }
}
export const hasWork = (s: Session) => Object.keys(s.decisions).length > 0 || Object.values({ ...s.notes, ...s.drafts }).some(t => t.trim())
export const confirmLoss = (s: Session) => !hasWork(s) || window.confirm('This discards your decisions and notes. Export a report first if you need them. Continue?')

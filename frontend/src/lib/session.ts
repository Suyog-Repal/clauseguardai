import type { ParsedContract } from './api'
import type { Decision, Decisions } from './decisions'
import type { ReviewReport } from './reviews'

export const panels = ['Findings', 'Decisions', 'Coverage', 'Activity'] as const

/** The open contract. Kept in this tab only and lost on reload. */
export interface Session {
  contract: { file: File; parsed: ParsedContract } | null
  report: ReviewReport | null
  selected: string | null
  panel: typeof panels[number]
  tab: 'contract' | 'review' // which pane small screens show
  decisions: Decisions // by finding; no entry means pending
  history: Array<{ id: string; before?: Decision }> // for undo
  notes: Record<string, string>
  drafts: Record<string, string> // wording being typed, not yet accepted
  reviewer: string
}
export const noDecisions = { decisions: {}, history: [], notes: {}, drafts: {} }
export const noSession: Session = { contract: null, report: null, selected: null, panel: 'Findings', tab: 'review', reviewer: '', ...noDecisions }
export interface SessionProps { session: Session; update: (change: Partial<Session>) => void }

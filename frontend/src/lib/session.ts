import type { ParsedContract } from './api'
import type { ReviewReport } from './reviews'

export const panels = ['Findings', 'Coverage', 'Activity'] as const

/** The open contract. Kept in this tab only and lost on reload. */
export interface Session {
  contract: { file: File; parsed: ParsedContract } | null
  report: ReviewReport | null
  selected: string | null
  panel: typeof panels[number]
  tab: 'contract' | 'review' // which pane small screens show
}
export const noSession: Session = { contract: null, report: null, selected: null, panel: 'Findings', tab: 'review' }
export interface SessionProps { session: Session; update: (change: Partial<Session>) => void }

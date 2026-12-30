import { base } from './api'

export const steps = {
  parse: 'Validating and parsing the contract',
  understand: 'Reading clauses',
  retrieve: 'Finding applicable policies',
  validate_evidence: 'Checking evidence',
  evaluate: 'Evaluating policies',
  assess_confidence: 'Rating confidence',
  redline: 'Drafting recommendations',
  validate_recommendations: 'Checking proposed wording',
  human_review: 'Applying human review rules',
  assemble: 'Assembling the report',
}
export type Step = keyof typeof steps
export type Status = 'COMPLIANT' | 'VIOLATION' | 'NEEDS_REVIEW' | 'NOT_APPLICABLE' | 'NOT_EVALUATED'

export interface Evidence { clause_id: string; sources: string[]; quote: string }
export interface Reason { code: string; basis: 'official' | 'product' | 'guardrail'; message: string }

export interface Confidence {
  level: 'high' | 'medium' | 'low'
  reasons: Array<{ code: string; effect: 'supports' | 'medium' | 'low'; message: string }>
}

export interface Finding {
  id: string
  title: string
  rule_id: string
  clause_id: string | null
  text_status: 'original' | 'proposed_final' | null
  status: Status
  observed: string | null
  expected: string
  explanation: string
  evidence: Evidence[]
  evidence_status: 'validated' | 'partial' | 'invalid' | 'none'
  confidence: Confidence
  severity: 'low' | 'medium' | 'high' | 'critical' | null
  escalation_reasons: Reason[]
  requires_human_review: boolean
}

export interface Recommendation {
  finding_id: string
  clause_id: string
  kind: 'replacement' | 'conditional' | 'clarification'
  original_text: string | null
  proposed_text: string | null
  withheld_reason: string | null
  explanation: string
  business_rationale: string
  assumptions: string[]
  unresolved_issues: string[]
  checks: Array<{ code: string; outcome: 'passed' | 'failed' | 'unverified'; message: string }>
  confidence: Confidence
  disposition: 'verified_suggestion' | 'review_required' | 'withheld' | 'clarification'
  escalation_required: boolean
  approval_status: 'pending_human_approval'
}

export interface Notice { code: string; message: string; clause_id: string | null; rule_id: string | null }

export interface ReviewReport {
  playbook_id: string
  playbook_version: string
  model: string
  status: 'complete' | 'incomplete'
  incomplete_reasons: Notice[]
  conclusion: string
  requires_human_review: boolean
  coverage: Array<{ rule_id: string; title: string; state: 'evaluated' | 'no_clause_found' | 'unknown'; statuses: Status[] }>
  findings: Finding[]
  recommendations: Recommendation[]
  warnings: Notice[]
  unanalyzed_clause_ids: string[]
  trace: Array<{
    step: Step
    status: 'completed' | 'partial' | 'failed' | 'skipped'
    duration_ms: number
    counts: Record<string, number>
    calls: Array<{ agent: string; status: string; attempts: number; latency_ms: number; prompt_tokens: number; completion_tokens: number }>
  }>
  notice: string
}

export interface Progress { step: Step; completed: number; total: number }

const errors: Record<string, string> = {
  ai_not_configured: 'AI review is not configured on the server.',
  ai_auth_failed: 'The server could not sign in to the AI provider. Contact your administrator.',
  model_unavailable: 'The configured AI model is not available. Contact your administrator.',
  rate_limited: 'The AI provider’s usage limit was reached. Wait a few minutes and try again.',
  timeout: 'The AI provider took too long to respond. Try again.',
  deadline_exceeded: 'The review ran out of time. Try again or use a shorter contract.',
  review_busy: 'Other reviews are running.',
  quota_exhausted: 'The AI provider’s usage quota is used up, so new reviews cannot run yet. You can still parse and read contracts.',
  review_limit_reached: 'You have reached the review limit for now.',
  daily_limit_reached: 'ClauseGuard has reached its daily review limit.',
  playbook_not_found: 'The selected playbook is no longer available.',
}
const IDLE_MS = 45000 // the server sends a heartbeat every 10 seconds

class ReviewFailure extends Error {}

function wait(seconds: number) {
  if (seconds < 90) return 'a minute'
  if (seconds < 5400) return `${Math.ceil(seconds / 60)} minutes`
  return `${Math.ceil(seconds / 3600)} hours`
}

function failure(code: unknown, retryAfter?: number | null) {
  const message = errors[String(code)] ?? 'The review could not be completed. Try again.'
  return new ReviewFailure(retryAfter ? `${message} Try again in about ${wait(retryAfter)}.` : message)
}

export async function reviewContract(file: File, playbookId: string, signal: AbortSignal,
  progress: (event: Progress) => void): Promise<ReviewReport> {
  const idle = new AbortController()
  let timer = setTimeout(() => idle.abort(), 120000) // includes the upload
  const form = new FormData()
  form.append('playbook_id', playbookId)
  form.append('file', file)
  try {
    const response = await fetch(base + '/api/v1/contracts/review', {
      method: 'POST', body: form, signal: AbortSignal.any([signal, idle.signal]),
      headers: { Accept: 'application/x-ndjson' },
    })
    if (!response.ok || !response.body) {
      const body = await response.json().catch(() => null) as { error?: { code?: string; retry_after?: number } } | null
      throw failure(body?.error?.code, body?.error?.retry_after)
    }
    const reader = response.body.pipeThrough(new TextDecoderStream()).getReader()
    let buffer = ''
    for (;;) {
      clearTimeout(timer)
      timer = setTimeout(() => idle.abort(), IDLE_MS)
      const { done, value } = await reader.read()
      if (done) throw new ReviewFailure('The connection closed before the review finished. Try again.')
      const lines = (buffer + value).split('\n')
      buffer = lines.pop() ?? ''
      for (const line of lines) {
        const event = JSON.parse(line) as { type: string; code?: string; retry_after?: number | null; report?: ReviewReport } & Progress
        if (event.type === 'progress') progress(event)
        else if (event.type === 'error') throw failure(event.code, event.retry_after)
        else if (event.type === 'report' && event.report) return event.report
      }
    }
  } catch (error) {
    if (error instanceof ReviewFailure || signal.aborted) throw error
    throw new Error(idle.signal.aborted ? 'The server stopped responding. Try again.'
      : 'Cannot reach the API. Check your connection and try again.', { cause: error })
  } finally {
    clearTimeout(timer)
  }
}

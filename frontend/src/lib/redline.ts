import type { Action, Decisions } from './decisions'
import type { Finding, Recommendation, ReviewReport } from './reviews'

export type Span = [start: number, end: number]
export interface Part { kind: 'same' | 'del' | 'ins'; text: string }
export interface Segment {
  text: string
  mark?: { finding: Finding; kind: 'edit' | 'withheld' | 'evidence'; proposed: string | null; action?: Action }
}

const plain = (text: string) => text.replace(/[‘’‛]/g, "'").replace(/[“”‟]/g, '"').replace(/[‐‑‒–—]/g, '-')

/** Find a quotation, ignoring only typography and spacing. */
export function locate(text: string, quote: string): Span | null {
  const words = plain(quote).split(/\s+/).filter(Boolean)
  if (!words.length) return null
  const pattern = words.map(w => w.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('\\s+')
  const match = new RegExp(pattern).exec(plain(text)) // plain() keeps every offset
  return match && [match.index, match.index + match[0].length]
}

/** Word-level changes between two passages. Falls back to a full swap when little is shared. */
export function diffWords(before: string, after: string): Part[] {
  const a = before.match(/\S+\s*/g) ?? [], b = after.match(/\S+\s*/g) ?? []
  const swap: Part[] = [{ kind: 'del', text: before }, { kind: 'ins', text: after }]
  if (a.length * b.length > 1e6) return swap
  const words = (token = '') => plain(token).trim()
  const same = (i: number, j: number) => words(a[i]) === words(b[j])
  // best(i, j) is the longest run of shared words from positions i and j onward.
  const width = b.length + 1
  const table = new Uint16Array((a.length + 1) * width)
  const best = (i: number, j: number) => table[i * width + j] ?? 0
  for (let i = a.length - 1; i >= 0; i--) {
    for (let j = b.length - 1; j >= 0; j--) {
      table[i * width + j] = same(i, j) ? best(i + 1, j + 1) + 1 : Math.max(best(i + 1, j), best(i, j + 1))
    }
  }
  if (best(0, 0) < Math.min(a.length, b.length) * 0.3) return swap
  const parts: Part[] = []
  const add = (kind: Part['kind'], text: string) => {
    const last = parts.at(-1)
    if (last?.kind === kind) last.text += text
    else parts.push({ kind, text })
  }
  let i = 0, j = 0
  while (i < a.length || j < b.length) {
    if (i < a.length && j < b.length && same(i, j)) {
      const from = a[i++] ?? '', to = b[j++] ?? ''
      add('same', to)
      if (/\s$/.test(from) && !/\s$/.test(to)) add('del', ' ') // the sentence ends here now
    }
    else if (i < a.length && (j >= b.length || best(i + 1, j) >= best(i, j + 1))) add('del', a[i++] ?? '')
    else add('ins', b[j++] ?? '')
  }
  return parts
}

/** Split a clause into plain text and the passages that findings refer to. */
export function segments(text: string, clauseId: string, report: ReviewReport | null, decisions: Decisions = {}): Segment[] {
  if (!report) return [{ text }]
  const drafts = new Map(report.recommendations.map(r => [r.finding_id, r]))
  const marks: Array<{ span: Span; mark: NonNullable<Segment['mark']> }> = []
  const place = (quote: string | null | undefined, mark: NonNullable<Segment['mark']>) => {
    const span = quote ? locate(text, quote) : null
    if (span && !marks.some(m => span[0] < m.span[1] && m.span[0] < span[1])) marks.push({ span, mark })
  }
  const own = report.findings.filter(f => f.clause_id === clauseId)
  const draft = (f: Finding): Recommendation | undefined => drafts.get(f.id)
  // Usable edits first: approved ones first, then the rest.
  const chosen = (f: Finding) => decisions[f.id]?.action
  const rank = (f: Finding) => chosen(f) === 'accept' || chosen(f) === 'edit' ? 0 : 1
  for (const f of [...own].sort((a, b) => rank(a) - rank(b))) {
    const proposed = decisions[f.id]?.text ?? draft(f)?.proposed_text
    if (proposed) place(draft(f)?.original_text, { finding: f, kind: 'edit', proposed, action: chosen(f) })
  }
  for (const f of own) if (draft(f)?.disposition === 'withheld' && chosen(f) !== 'edit') place(draft(f)!.original_text, { finding: f, kind: 'withheld', proposed: null })
  for (const f of own) {
    if (marks.some(m => m.mark.finding.id === f.id)) continue
    const quote = f.evidence.find(e => e.clause_id === clauseId)?.quote
    place(quote, { finding: f, kind: 'evidence', proposed: null })
  }
  marks.sort((x, y) => x.span[0] - y.span[0])
  const result: Segment[] = []
  let at = 0
  for (const { span, mark } of marks) {
    if (span[0] > at) result.push({ text: text.slice(at, span[0]) })
    result.push({ text: text.slice(...span), mark })
    at = span[1]
  }
  if (at < text.length) result.push({ text: text.slice(at) })
  return result
}

const risk = { critical: 4, high: 3, medium: 2, low: 1 }
const order = { VIOLATION: 0, NEEDS_REVIEW: 1, NOT_EVALUATED: 2, COMPLIANT: 3, NOT_APPLICABLE: 4 }
export const byRisk = (a: Finding, b: Finding) => order[a.status] - order[b.status]
  || (b.severity ? risk[b.severity] : 0) - (a.severity ? risk[a.severity] : 0) || a.rule_id.localeCompare(b.rule_id)

/** First line of a clause without its own number. */
export const clauseTitle = (text: string) => (text.split('\n', 1)[0] ?? '').replace(/^\d+(\.\d+)*\.?\s+/, '').slice(0, 80)

export function scrollTo(id: string, block: ScrollLogicalPosition = 'center') {
  const still = window.matchMedia('(prefers-reduced-motion: reduce)').matches
  document.getElementById(id)?.scrollIntoView({ block, behavior: still ? 'auto' : 'smooth' })
}

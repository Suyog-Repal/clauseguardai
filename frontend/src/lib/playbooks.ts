import { getAwake } from './api'

export interface PlaybookSummary {
  id: string
  name: string
  version: string
  organization: string
  description: string
  rule_count: number
  categories: string[]
}

export type Condition = { id: string; label: string } & (
  | { type: 'numeric'; fact: string; operator: 'lte' | 'gte'; value: number; unit: string }
  | { type: 'boolean'; fact: string; expected: boolean }
  | { type: 'semantic'; fact: string; accepted: string[]; rejected: string[] }
  | { type: 'mutual_obligation'; obligation: string }
)

export interface Rule {
  id: string
  title: string
  category: string
  evaluation_type: 'numeric' | 'boolean' | 'semantic' | 'compound'
  official: { description: string; rationale: string; escalation_required: boolean }
  applies_when: { label: string; expected: boolean } | null
  conditions: Condition[]
  product_defaults: {
    severity: 'low' | 'medium' | 'high' | 'critical'
    escalate_violations: boolean
    min_extraction_confidence: number
    guidance: string
    review_checks: Array<{ id: string; label: string; message: string }>
  }
}

export interface Playbook {
  id: string
  name: string
  version: string
  organization: string
  description: string
  rules: Rule[]
}

async function get<T>(path: string, signal: AbortSignal): Promise<T> {
  const response = await getAwake('/api/v1/playbooks' + path, signal)
  if (!response.ok) throw new Error('Playbook request failed')
  return await response.json() as T
}

export const listPlaybooks = (signal: AbortSignal) => get<PlaybookSummary[]>('', signal)
export const getPlaybook = (id: string, signal: AbortSignal) =>
  get<Playbook>('/' + encodeURIComponent(id), signal)

export function label(value: string) {
  const text = value.replaceAll('_', ' ').replaceAll('-', ' ')
  return text.charAt(0).toUpperCase() + text.slice(1)
}

/** Policy data names the two sides abstractly. Say which one is the reader's. */
export const parties = (text: string) => text
  .replace(/\b([\w ]+?) \(\1\)/gi, '$1')
  .replace(/\borganization customer\b/gi, 'your organization’s customer')
  .replace(/\borganization favorable\b/gi, 'favorable to your organization')
  .replace(/(?<!your )\borganization\b/gi, 'your organization')

export function conditionText(c: Condition): string {
  switch (c.type) {
    case 'numeric': return `${c.operator === 'lte' ? 'At most' : 'At least'} ${c.value} ${c.unit.replaceAll('_', ' ')}`
    case 'boolean': return c.expected ? 'Yes' : 'No'
    case 'semantic': return label(parties(c.accepted.map(v => v.replaceAll('_', ' ')).join(' or ')))
    case 'mutual_obligation': return 'Both parties'
  }
}

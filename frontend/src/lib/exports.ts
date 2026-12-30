import { base, checkHealth } from './api'
import type { Session } from './session'

export type Format = 'report_pdf' | 'report_docx' | 'revised_docx'
export interface ExportResult {
  filename: string; media_type: string; content: string | null
  applied: string[]; withheld: Array<{ finding_id: string; title: string; reason: string }>
}

const errors: Record<string, string> = {
  too_many_requests: 'Too many requests in a short time. Wait a minute and try again.',
  export_mismatch: 'These results do not belong to the open document. Run the review again.',
  decision_not_allowed: 'One decision accepts wording that is not available. Check your decisions and try again.',
  placeholder_wording: 'Some approved wording still has a blank to fill in.',
  invalid_wording: 'Some of your wording is empty or has characters that Word cannot store.',
  export_failed: 'The revised contract did not pass its final check, so no file was created.',
}

export async function exportReview(session: Session, format: Format, signal: AbortSignal): Promise<ExportResult> {
  const { contract, report, decisions, notes, reviewer } = session
  if (!contract || !report) throw new Error('There is no review to export.')
  const ids = new Set([...Object.keys(decisions), ...Object.keys(notes).filter(id => notes[id]?.trim())])
  const entries = [...ids].map(id => ({ finding_id: id, action: decisions[id]?.action ?? null, text: decisions[id]?.text ?? null,
    note: notes[id]?.trim() ?? '', decided_at: decisions[id]?.at ?? null }))
  const form = new FormData()
  form.append('request', JSON.stringify({ format, report, entries, reviewer: reviewer.trim() }))
  form.append('file', contract.file)
  let response: Response
  try {
    await checkHealth(signal) // the server may be asleep
    response = await fetch(base + '/api/v1/contracts/export', { method: 'POST', body: form, signal: AbortSignal.any([signal, AbortSignal.timeout(90000)]) })
  } catch (cause) {
    throw new Error('Cannot reach the API. Your decisions are still here. Try again.', { cause })
  }
  const body = await response.json().catch(() => null) as (ExportResult & { error?: { code?: string } }) | null
  if (!response.ok || !body || !Array.isArray(body.withheld)) throw new Error(errors[body?.error?.code ?? ''] ?? 'The file could not be created. Try again.')
  return body
}

export function download({ content, media_type, filename }: ExportResult) {
  if (!content) return
  const bytes = Uint8Array.from(atob(content), c => c.charCodeAt(0))
  const url = URL.createObjectURL(new Blob([bytes], { type: media_type }))
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  link.click()
  setTimeout(() => URL.revokeObjectURL(url), 10000)
}

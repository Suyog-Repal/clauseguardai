export const base = (import.meta.env.VITE_API_BASE_URL?.trim() || 'http://127.0.0.1:8000')
  .replace(/\/+$/, '').replace(/\/api\/v1$/, '')

// A sleeping host takes about a minute to start. Until then it may hold the request,
// return a gateway error, or send a page without CORS headers, which looks like a network error.
const WAKE_MS = 100000
const RETRY_MS = 3000

/** Read from the API, waiting while it starts. Only for GET: uploads and reviews are never repeated. */
export async function getAwake(path: string, signal: AbortSignal): Promise<Response> {
  const deadline = Date.now() + WAKE_MS
  const timeout = AbortSignal.timeout(WAKE_MS)
  for (;;) {
    const last = Date.now() + RETRY_MS >= deadline
    try {
      const response = await fetch(base + path, { signal: AbortSignal.any([signal, timeout]), cache: 'no-store' })
      if (last || ![502, 503, 504].includes(response.status)) return response
    } catch (error) {
      if (last || signal.aborted || timeout.aborted) throw error
    }
    await new Promise(resolve => setTimeout(resolve, RETRY_MS))
    signal.throwIfAborted()
  }
}

export interface Revision {
  kind: 'insertion' | 'deletion' | 'move_to' | 'move_from' | 'paragraph_inserted' | 'paragraph_joined'
  text: string
  source: string
  revision_id: string | null
  author: string | null
  date: string | null
}

export interface ParsedContract {
  metadata: { filename: string; size_bytes: number; clause_count: number }
  clauses: Array<{
    id: string
    kind: 'heading' | 'numbered' | 'table' | 'unclassified'
    level: number
    text: string
    sources: string[]
    parent_id: string | null
    section: string[]
    revisions: Revision[]
    text_status: 'original' | 'proposed_final'
    requires_human_review: boolean
  }>
  removed: Array<{ source: string; parent_id: string | null; section: string[]; revisions: Revision[] }>
  requires_human_review: boolean
  warnings: Array<{ code: string; message: string; clause_id: string | null }>
}

const errors: Record<string, string> = {
  too_many_requests: 'Too many documents were uploaded in a short time. Wait a minute and try again.',
  invalid_docx: 'This document is damaged or is not a DOCX. Save a new copy in Word.',
  empty_document: 'No readable body text found. Choose a document with selectable text.',
  unsupported_file: 'Choose a standard Word document (.docx).',
  unsafe_archive: 'This document contains unsupported or unsafe package contents.',
  archive_limit: 'The expanded document is too large or complex. Try a smaller document.',
  file_too_large: 'This file exceeds the server upload limit.',
}

export async function parseContract(file: File, signal: AbortSignal,
  progress: (percent: number) => void): Promise<ParsedContract> {
  await checkHealth(signal).catch(() => { throw new Error('Cannot reach the API. Wait a minute and try again.') })
  progress(0)
  return new Promise((resolve, reject) => {
    const request = new XMLHttpRequest()
    const form = new FormData()
    form.append('file', file)
    request.open('POST', base + '/api/v1/contracts/parse')
    request.responseType = 'json'
    request.timeout = 60000
    signal.addEventListener('abort', () => request.abort(), { once: true })
    request.upload.onprogress = event => {
      if (event.lengthComputable) progress(Math.floor(event.loaded / event.total * 100))
    }
    request.upload.onload = () => progress(100)
    request.onload = () => {
      const data = request.response
      if (request.status === 200 && data?.metadata && data.clauses?.length && Array.isArray(data.removed) && Array.isArray(data.warnings)) {
        resolve(data)
      } else {
        reject(new Error(errors[data?.error?.code] ?? 'Unable to parse this document. Please try again.'))
      }
    }
    request.onerror = () => reject(new Error('Cannot reach the API. Check your connection and retry.'))
    request.ontimeout = () => reject(new Error('Parsing timed out. Try again or choose a smaller file.'))
    request.onabort = () => reject(new Error('Cancelled'))
    request.send(form)
  })
}

export async function checkHealth(signal: AbortSignal): Promise<void> {
  const response = await getAwake('/api/v1/health', signal)
  const data: unknown = response.ok ? await response.json() : null
  if (!data || typeof data !== 'object' || !('status' in data) || data.status !== 'ok') {
    throw new Error('API unavailable')
  }
}


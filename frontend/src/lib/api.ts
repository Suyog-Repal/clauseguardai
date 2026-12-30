const base = (import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000').replace(/\/+$/, '')

export async function checkHealth(signal: AbortSignal): Promise<void> {
  const response = await fetch(base + '/api/v1/health', { signal, cache: 'no-store' })
  const data: unknown = response.ok ? await response.json() : null
  if (!data || typeof data !== 'object' || !('status' in data) || data.status !== 'ok') {
    throw new Error('API unavailable')
  }
}


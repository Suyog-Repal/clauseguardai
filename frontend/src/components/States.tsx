import { useEffect, useState, type ReactNode } from 'react'
import { CircleAlert, LoaderCircle, RefreshCw } from 'lucide-react'
import { checkHealth } from '../lib/api'

export function EmptyState({ children }: { children: ReactNode }) {
  return <div className="rounded-xl border border-slate-200 bg-white p-8 text-slate-600">{children}</div>
}

export function ErrorState({ children }: { children: ReactNode }) {
  return <div role="alert" className="flex items-center justify-center gap-2 text-sm text-red-700">
    <CircleAlert size={16} />{children}
  </div>
}

/** Explains a long wait. Free hosting sleeps when idle. */
export function Waking() {
  const [slow, setSlow] = useState(false)
  useEffect(() => {
    const timer = setTimeout(() => setSlow(true), 4000)
    return () => clearTimeout(timer)
  }, [])
  return slow && <span>· the server may take a minute to start</span>
}

export function LoadingState() {
  return <span role="status" className="flex items-center gap-2">
    <LoaderCircle size={15} className="motion-safe:animate-spin" />Checking API<Waking />
  </span>
}

export function ApiStatus() {
  const [status, setStatus] = useState<'loading' | 'online' | 'offline'>('loading')
  useEffect(() => {
    if (status !== 'loading') return
    const controller = new AbortController()
    let active = true
    checkHealth(controller.signal).then(
      () => { if (active) setStatus('online') },
      () => { if (active) setStatus('offline') },
    )
    return () => { active = false; controller.abort() }
  }, [status])

  if (status === 'loading') return <LoadingState />
  if (status === 'offline') return <button onClick={() => setStatus('loading')}
    className="flex items-center gap-2 text-red-700">API offline · Retry <RefreshCw size={14} /></button>
  return <span role="status" className="flex items-center gap-2">
    <span className="size-2 rounded-full bg-emerald-600" />API connected
  </span>
}


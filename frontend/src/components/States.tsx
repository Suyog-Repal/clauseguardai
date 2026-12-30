import { useEffect, useState, type ReactNode } from 'react'
import { CircleAlert, LoaderCircle, RefreshCw } from 'lucide-react'
import { checkHealth } from '../lib/api'

export function EmptyState({ title, children }: { title?: string; children: ReactNode }) {
  return <div className="rounded-md border border-dashed border-line px-6 py-10 text-center text-sm text-soft">
    {title && <h2 className="mb-1 text-base font-semibold text-ink">{title}</h2>}{children}
  </div>
}

export function ErrorState({ title, children }: { title?: string; children: ReactNode }) {
  return <div role="alert" className="appear flex items-start gap-2.5 rounded-md bg-risk-tint px-4 py-3 text-left text-sm text-risk">
    <CircleAlert size={17} className="mt-0.5 shrink-0" aria-hidden /><div>{title && <p className="font-semibold">{title}</p>}{children}</div>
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

export function Skeleton({ rows }: { rows: number }) {
  return <div aria-hidden className="divide-y divide-hair">{Array.from({ length: rows }, (_, i) =>
    <div key={i} className="flex gap-4 py-4 motion-safe:animate-pulse"><span className="h-4 w-14 rounded-sm bg-line/70" />
      <span className="h-4 rounded-sm bg-line/70" style={{ width: 30 + (i * 17) % 40 + '%' }} /></div>)}</div>
}

/** A page with one line struck out and one written in. Decorative. */
export function Sheet({ className = '' }: { className?: string }) {
  const bar = (w: string, c = 'bg-line') => <span className={'block h-1.5 rounded-[1px] ' + c} style={{ width: w }} />
  return <div aria-hidden className={'relative space-y-3 rounded-sm border border-line bg-paper p-6 shadow-[0_18px_40px_-24px_rgb(53_32_47/.45)] ' + className}>
    {bar('45%', 'bg-ink/60')}{bar('100%')}{bar('94%')}{bar('70%')}
    <span className="relative block pt-2">{bar('88%', 'bg-risk/35')}<span className="absolute bottom-0.5 left-0 h-px w-[92%] bg-risk" /></span>
    <span className="block border-b-2 border-plum pb-1.5">{bar('96%', 'bg-plum/55')}</span>
    <span className="block pt-2" />{bar('98%')}{bar('90%')}{bar('38%')}
  </div>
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

  if (status === 'offline') return <button onClick={() => setStatus('loading')}
    className="flex h-9 items-center gap-2 rounded-md bg-white px-2.5 font-semibold text-risk">API offline <span className="max-sm:sr-only">· Retry</span><RefreshCw size={14} aria-hidden /></button>
  return <span role="status" className="flex items-center gap-2 text-white/80">
    {status === 'loading' ? <><LoaderCircle size={14} className="motion-safe:animate-spin" aria-hidden />
      <span className="max-md:sr-only">Checking API<span className="max-lg:sr-only"><Waking /></span></span></>
      : <><span className="size-2 rounded-full bg-[#9fd0b4]" aria-hidden /><span className="max-md:sr-only">API connected</span></>}
  </span>
}

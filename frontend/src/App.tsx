import { useEffect, useState } from 'react'
import { flushSync } from 'react-dom'
import { ApiStatus } from './components/States'
import { Logo } from './components/Logo'
import { DocumentPicker } from './components/DocumentPicker'
import { Overview } from './components/Overview'
import { Playbook } from './components/Playbook'
import { scrollTo } from './lib/redline'
import { noSession, type Session } from './lib/session'

const pages = ['Overview', 'Review', 'Playbook'] as const
type Page = typeof pages[number]
const paths: Record<Page, string> = { Overview: '/app/overview', Review: '/app', Playbook: '/app/playbook' }
const current = () => pages.find(p => paths[p] === location.pathname.replace(/\/+$/, '')) ?? 'Review'

export default function App() {
  const [page, setPage] = useState<Page>(current)
  const [session, setSession] = useState<Session>(noSession)
  const update = (change: Partial<Session>) => setSession(old => ({ ...old, ...change }))
  const working = page === 'Review' && session.contract !== null

  useEffect(() => { document.title = page + ' | ClauseGuard AI' }, [page])
  useEffect(() => { // browser back and forward move between pages without losing the session
    const move = () => setPage(current())
    window.addEventListener('popstate', move)
    return () => window.removeEventListener('popstate', move)
  }, [])

  function go(next: Page) {
    if (next !== page) history.pushState(null, '', paths[next])
    setPage(next)
    window.scrollTo(0, 0)
  }
  function openFinding(id: string) {
    flushSync(() => { go('Review'); update({ tab: 'review', panel: 'Findings', selected: id }) })
    scrollTo('finding-' + id, 'nearest')
    scrollTo('mark-' + id)
  }

  return <div className={'flex min-h-dvh flex-col ' + (working ? 'lg:h-dvh lg:overflow-clip' : '')}>
    <a href="#main" className="sr-only z-50 rounded-md bg-paper px-4 py-2 font-semibold focus:not-sr-only focus:fixed focus:top-2 focus:left-2">Skip to content</a>
    <header className="sticky top-0 z-30 flex h-14 shrink-0 items-center gap-4 bg-shell px-4 text-sm text-white sm:gap-8 sm:px-6">
      <a href="/" title="Product home" className="flex items-center gap-2.5 rounded-sm text-base font-semibold whitespace-nowrap">
        <Logo /><span className="max-sm:sr-only">ClauseGuard AI</span></a>
      <nav aria-label="Main" className="flex h-full gap-1">
        {pages.map(name => <button key={name} onClick={() => go(name)} aria-current={page === name ? 'page' : undefined}
          className="border-b-2 border-transparent px-2.5 pt-0.5 font-medium text-white/75 transition-colors hover:text-white focus-visible:-outline-offset-4 aria-[current]:border-[#d3a3c3] aria-[current]:text-white sm:px-3">{name}</button>)}
      </nav>
      <div className="ml-auto text-xs font-medium"><ApiStatus /></div>
    </header>
    <main id="main" tabIndex={-1} className={'min-h-0 flex-1 outline-none ' + (working ? '' : 'mx-auto w-full max-w-6xl px-4 py-8 sm:px-8 sm:py-12')}>
      <div hidden={page !== 'Review'} className={working ? 'h-full' : ''}><DocumentPicker session={session} update={update} /></div>
      {page === 'Overview' && <Overview session={session} openReview={() => go('Review')} openPlaybook={() => go('Playbook')} openFinding={openFinding} />}
      {page === 'Playbook' && <Playbook />}
    </main>
  </div>
}

import { useState } from 'react'
import { flushSync } from 'react-dom'
import { createRoot } from 'react-dom/client'
import { ApiStatus } from './components/States'
import { DocumentPicker } from './components/DocumentPicker'
import { Overview } from './components/Overview'
import { Playbook } from './components/Playbook'
import { scrollTo } from './lib/redline'
import { noSession, type Session } from './lib/session'
import '@fontsource-variable/instrument-sans'
import '@fontsource-variable/source-serif-4'
import './styles.css'

const pages = ['Overview', 'Review', 'Playbook'] as const
type Page = typeof pages[number]

function App() {
  const [page, setPage] = useState<Page>('Review')
  const [session, setSession] = useState<Session>(noSession)
  const update = (change: Partial<Session>) => setSession(old => ({ ...old, ...change }))
  const working = page === 'Review' && session.contract !== null

  function go(next: Page) {
    setPage(next)
    window.scrollTo(0, 0)
  }
  function openFinding(id: string) {
    flushSync(() => { setPage('Review'); update({ tab: 'review', panel: 'Findings', selected: id }) })
    scrollTo('finding-' + id, 'nearest')
    scrollTo('mark-' + id)
  }

  return <div className={'flex min-h-dvh flex-col ' + (working ? 'lg:h-dvh lg:overflow-clip' : '')}>
    <a href="#main" className="sr-only z-50 rounded-md bg-paper px-4 py-2 font-semibold focus:not-sr-only focus:fixed focus:top-2 focus:left-2">Skip to content</a>
    <header className="sticky top-0 z-30 flex h-14 shrink-0 items-center gap-4 bg-shell px-4 text-sm text-white sm:gap-8 sm:px-6">
      <div className="flex items-center gap-2.5 text-base font-semibold whitespace-nowrap">
        <svg width="26" height="26" viewBox="0 0 26 26" aria-hidden><rect width="26" height="26" rx="4" fill="#f1ece8" />
          <path d="M6 7.5h14M6 18.5h9" stroke="#35202f" strokeWidth="2.4" /><path d="M6 13h14" stroke="#a3608c" strokeWidth="4.5" /></svg>
        <span className="max-sm:sr-only">ClauseGuard AI</span>
      </div>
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

createRoot(document.getElementById('root')!).render(<App />)

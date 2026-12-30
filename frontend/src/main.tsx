import { useState } from 'react'
import { createRoot } from 'react-dom/client'
import { BookOpen, ChevronRight, FilePlus2, LayoutGrid, PanelLeft, ShieldCheck, Menu, X } from 'lucide-react'
import { Button } from './components/ui/button'
import { ApiStatus, EmptyState } from './components/States'
import { DocumentPicker } from './components/DocumentPicker'
import { Playbook } from './components/Playbook'
import '@fontsource-variable/inter'
import './styles.css'

const pages = {
  Overview: LayoutGrid,
  'New Review': FilePlus2,
  Playbook: BookOpen,
}
type Page = keyof typeof pages

function App() {
  const [page, setPage] = useState<Page>('New Review')
  const [collapsed, setCollapsed] = useState(false)
  const [open, setOpen] = useState(false)
  const [preview, setPreview] = useState(false)
  const nav = (compact: boolean) => <nav aria-label="Workspace" className="space-y-1 px-3 py-5">
    {(Object.keys(pages) as Page[]).map(name => {
      const Icon = pages[name]
      return <button key={name} title={name} aria-label={name}
        aria-current={page === name ? 'page' : undefined}
        onClick={() => { setPage(name); setOpen(false) }}
        className="flex h-11 w-full items-center gap-3 rounded-lg px-3.5 text-sm font-medium text-slate-300 hover:bg-white/10 aria-[current]:bg-[#214278] aria-[current]:text-white">
        <Icon size={20} className={page === name ? 'text-blue-300' : ''} />
        {!compact && name}
      </button>
    })}
  </nav>
  const brand = <div className="flex items-center gap-2 whitespace-nowrap text-lg font-semibold tracking-tight text-white">
    <ShieldCheck className="text-blue-400" size={28} />ClauseGuard <span className="-ml-1 text-blue-300">AI</span>
  </div>
  return <div className="flex min-h-dvh">
    <aside className={'hidden shrink-0 bg-[#0d1d38] md:block ' + (collapsed ? 'w-18' : 'w-60')}>
      <div className="flex h-18 items-center justify-center border-b border-white/10">
        {collapsed ? <ShieldCheck className="text-blue-400" size={28} /> : brand}
      </div>
      {nav(collapsed)}
    </aside>
    <div className="min-w-0 flex-1">
      <header className="flex h-16 items-center gap-2 bg-[#0d1d38] px-4 text-sm text-slate-600 md:h-18 md:border-b md:border-slate-200 md:bg-white md:px-7">
        <Button variant="ghost" aria-label="Toggle sidebar" aria-expanded={!collapsed} className="hidden md:flex" onClick={() => setCollapsed(!collapsed)}><PanelLeft /></Button>
        <div className="hidden items-center gap-3 md:flex">Workspace <ChevronRight size={14} /><span className="font-medium text-slate-900">{page}</span></div>
        <div className="md:hidden">{brand}</div>
        
        <Button variant="ghost" aria-label="Toggle navigation" aria-expanded={open} className="ml-auto text-white md:hidden" onClick={() => setOpen(!open)}>{open ? <X /> : <Menu />}</Button>
      </header>
      {open && <div className="bg-[#0d1d38] md:hidden">{nav(false)}</div>}
      <div className="flex justify-end px-4 pt-3 text-xs font-medium text-slate-600 md:absolute md:top-0 md:right-8 md:h-18 md:items-center md:pt-0"><ApiStatus /></div>
      <main className={'mx-auto px-4 py-6 sm:px-8 ' + (preview && page === 'New Review' ? 'max-w-7xl' : page === 'Playbook' ? 'max-w-5xl' : 'max-w-4xl lg:py-14')}>
        <h1 className="mb-2 text-3xl font-semibold tracking-tight">{page === 'New Review' ? (preview ? 'Contract preview' : 'New contract review') : page}</h1>
        <div hidden={page !== 'New Review'}>
          {!preview && <p className="mb-7 text-slate-600">Choose a vendor contract to prepare for review against your company playbook.</p>}
          <DocumentPicker onPreview={setPreview} />
          {!preview && <><h2 className="mt-9 mb-4 text-sm font-semibold">Planned review workflow</h2>
          <ol className="grid gap-4 sm:grid-cols-3">
            {['Compare clauses to policy', 'Draft replacement language', 'Flag uncertain findings'].map((label, i) =>
              <li key={label} className="flex items-start gap-2 text-sm text-slate-600">
                <span className="rounded bg-slate-200 px-1.5 py-0.5 text-xs font-semibold text-slate-700">{i+1}</span>{label}
              </li>)}
          </ol></>}
        </div>
        {page === 'Overview' && <EmptyState>No review reports are available. Contract analysis is still in development.</EmptyState>}
        {page === 'Playbook' && <><p className="mb-5 text-slate-600">Policies used to assess vendor contracts.</p><Playbook /></>}
      </main>
    </div>
  </div>
}

createRoot(document.getElementById('root')!).render(<App />)


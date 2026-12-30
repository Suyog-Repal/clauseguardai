import { useEffect } from 'react'
import { ArrowRight } from 'lucide-react'
import { twMerge } from 'tailwind-merge'
import checks from '../assets/checks.webp'
import decision from '../assets/decision.webp'
import exported from '../assets/export.webp'
import workspace from '../assets/workspace.webp'
import workspaceSmall from '../assets/workspace-small.webp'
import { checkHealth } from '../lib/api'
import { Logo } from './Logo'
import { buttonVariants } from './ui/button'
import { DispositionGuide } from './ui/marks'

const source = 'https://github.com/Suyog-Repal/clauseguardai'
const wide = 'mx-auto w-full max-w-6xl px-4 sm:px-8'
const h2 = 'text-3xl leading-[1.1] font-semibold tracking-tight text-balance sm:text-[2.5rem]'

function Launch() {
  return <a href="/app" className={twMerge(buttonVariants(), 'h-12 bg-ground px-6 text-base text-shell hover:bg-white')}>Open ClauseGuard<ArrowRight /></a>
}

/** The product's core object: one sentence, its change, and why. From the sample agreement's real review. */
function Redline() {
  return <figure className="rounded-sm bg-paper text-ink shadow-[0_40px_80px_-32px_rgb(0_0_0/.6)]">
    <p className="px-6 pt-8 pb-7 font-doc text-2xl leading-[1.5] sm:px-9 sm:pt-10 sm:text-[1.75rem]">
      Customer shall pay all invoiced amounts within <del className="strike px-0.5 text-risk no-underline">15</del>{' '}
      <ins className="written bg-tint px-1 text-plum-dark decoration-plum">thirty (30)</ins> days of receipt.</p>
    <dl className="border-t border-line text-[0.9375rem]">{[
      ['Policy', 'Payment term of at least 30 days'], ['Evidence', 'Quotation matches the contract'],
      ['Checks', '11 of 11 passed'], ['Decision', 'Waiting for a person']].map(([k, v], i) =>
      <div key={k} className={'grid grid-cols-[6rem_1fr] border-b border-hair px-6 py-3 last:border-0 sm:px-9 ' + (i === 3 ? 'rounded-b-sm bg-tint font-semibold text-plum-dark' : '')}>
        <dt className={i === 3 ? '' : 'text-soft'}>{k}</dt><dd>{v}</dd></div>)}</dl>
    <figcaption className="sr-only">Example from a review of a sample vendor agreement.</figcaption>
  </figure>
}

type Lane = 'You' | 'AI model' | 'Fixed rules'
const lanes: Lane[] = ['You', 'AI model', 'Fixed rules']
const tones: Record<Lane, string> = { You: 'bg-paper text-ink', 'AI model': 'bg-plum text-white', 'Fixed rules': 'bg-shell text-white' }
const steps: Array<[Lane, string, string]> = [
  ['You', 'Open', 'Choose a Word contract and check how it was read.'],
  ['AI model', 'Read', 'State the terms of each clause and quote the words.'],
  ['Fixed rules', 'Compare', 'Match every quotation, then test the terms against policy.'],
  ['AI model', 'Draft', 'Write replacement wording for clauses that need it.'],
  ['Fixed rules', 'Verify', 'Check each draft and hold back anything unsafe.'],
  ['You', 'Decide', 'Accept, edit, reject or defer. Then export.'],
]
// Written out so that Tailwind can find the class names.
const columns = ['lg:col-start-2', 'lg:col-start-3', 'lg:col-start-4', 'lg:col-start-5', 'lg:col-start-6', 'lg:col-start-7']
const rows: Record<Lane, string> = { You: 'lg:row-start-1', 'AI model': 'lg:row-start-2', 'Fixed rules': 'lg:row-start-3' }

function Workflow() {
  return <div className="mt-10 grid gap-3 lg:grid-cols-[6.5rem_repeat(6,minmax(0,1fr))] lg:gap-y-0">
    {lanes.map(l => <p key={l} aria-hidden className={'hidden self-stretch border-t border-line py-4 text-sm font-semibold text-soft lg:col-span-7 lg:col-start-1 lg:block ' + rows[l]}>{l}</p>)}
    <ol className="contents">{steps.map(([lane, name, text], i) =>
      <li key={name} className={`rounded-md px-4 py-4 lg:my-3 ${tones[lane]} ${columns[i]} ${rows[lane]}`}>
        <p className="flex items-baseline justify-between gap-2 text-lg font-semibold">{name}<span className="text-sm font-normal opacity-80 lg:sr-only">{lane}</span></p>
        <p className="mt-1 text-sm leading-5.5 opacity-95">{text}</p></li>)}</ol>
  </div>
}

function Feature({ title, children, image, alt, size, flip = false }: {
  title: string; children: React.ReactNode; image: string; alt: string; size: [number, number]; flip?: boolean
}) {
  return <section className="grid items-center gap-8 md:grid-cols-2 md:gap-16">
    <div className={flip ? 'md:order-2' : ''}><h3 className="text-2xl leading-tight font-semibold tracking-tight text-balance">{title}</h3><div className="mt-3 max-w-prose space-y-3 text-soft">{children}</div></div>
    <img src={image} alt={alt} width={size[0]} height={size[1]} loading="lazy" className="h-auto w-full max-w-md justify-self-center rounded-md border border-line shadow-[0_24px_48px_-32px_rgb(53_32_47/.55)]" />
  </section>
}

export default function Landing() {
  useEffect(() => { // wakes a sleeping server while the visitor reads. Sends no data.
    const controller = new AbortController()
    checkHealth(controller.signal).catch(() => undefined)
    return () => controller.abort()
  }, [])
  return <>
    <a href="#main" className="sr-only z-50 rounded-md bg-paper px-4 py-2 font-semibold focus:not-sr-only focus:fixed focus:top-2 focus:left-2">Skip to content</a>
    <div className="bg-shell text-white">
      <header className={wide + ' flex h-18 items-center gap-8 text-sm'}>
        <span className="flex items-center gap-2.5 text-lg font-semibold whitespace-nowrap"><Logo size={28} />ClauseGuard AI</span>
        <nav aria-label="Page" className="ml-auto flex items-center gap-7 font-medium">
          {[['#workflow', 'How it works'], ['#oversight', 'Oversight'], ['#data', 'Your data']].map(([to, name]) =>
            <a key={to} href={to} className="py-2 text-white/80 transition-colors hover:text-white max-md:hidden">{name}</a>)}
          <a href="/app" className="flex h-10 items-center rounded-md border border-white/35 px-4 font-semibold transition-colors hover:border-white">Open app</a></nav>
      </header>
      <main id="main" tabIndex={-1} className="outline-none">
        <div className={wide + ' grid items-center gap-12 pt-10 pb-44 sm:pt-16 sm:pb-64 lg:grid-cols-[1.05fr_1fr] lg:gap-16'}>
          <div><h1 className="text-[2.5rem] leading-[1.05] font-semibold tracking-tight text-balance sm:text-6xl">Redline vendor contracts against your own policy</h1>
            <p className="mt-6 max-w-lg text-lg leading-8 text-white/85">ClauseGuard finds the clauses that break your playbook, quotes the evidence and drafts replacement wording. Your team makes every decision.</p>
            <div className="mt-9 flex flex-wrap items-center gap-x-6 gap-y-4"><Launch /><a href="#workflow" className="py-2 font-semibold underline decoration-white/40 underline-offset-6 hover:decoration-white">See how it works</a></div></div>
          <Redline />
        </div>
        <div className="bg-ground text-ink">
          <div className={wide}>
            <figure className="-translate-y-32 sm:-translate-y-48"><picture><source media="(max-width: 640px)" srcSet={workspaceSmall} width={890} height={1560} />
              <img src={workspace} width={2000} height={1250} alt="The ClauseGuard workspace. The contract shows suggested changes in place, next to a list of findings with their risk, confidence and decision." className="h-auto w-full rounded-lg border border-line shadow-[0_40px_80px_-40px_rgb(53_32_47/.7)]" /></picture>
              <figcaption className="mt-4 text-sm text-soft">A finished review of a sample agreement. Two of seven findings have been decided.</figcaption></figure>
          </div>
          <section id="workflow" className={wide + ' -mt-14 scroll-mt-8 pb-20 sm:-mt-24 sm:pb-28'}>
            <h2 className={h2 + ' max-w-2xl'}>AI reads and drafts. Fixed rules judge. People decide.</h2>
            <p className="mt-4 max-w-prose text-lg text-soft">No model decides whether a clause complies. Code compares the quoted terms with your playbook, so that comparison is the same every time.</p>
            <Workflow />
          </section>
          <div className="border-y border-line bg-paper/70"><div className={wide + ' space-y-20 py-20 sm:space-y-28 sm:py-28'}>
            <Feature title="Every suggestion shows its working" image={checks} size={[876, 974]} alt="Automated checks on an indemnification redline. Eleven passed. One is open because the trigger of the duty changed.">
              <p>Each draft is checked for invented numbers, unfamiliar names, reversed duties, contradictions and blanks. A redrafted clause is then tested against the policy again.</p>
              <p>Here the wording passed the policy, but one check stayed open: the duty’s trigger had changed. So it was marked for further review.</p></Feature>
            <Feature flip title="Nothing is approved until someone approves it" image={decision} size={[798, 504]} alt="The decision form with Accept, Edit, Reject and Defer, and a reviewer note.">
              <p>Accept the wording, write your own, reject it or leave it for later. Add a note, and undo any decision.</p>
              <p>Your decision is kept apart from the AI’s suggestion, so the report always shows both.</p></Feature>
            <Feature title="Hand over a clean contract and the reasons" image={exported} size={[876, 1288]} alt="The export panel with PDF and Word reports and the revised contract. A notice says three findings are still pending.">
              <p>Download the review as PDF or Word, with findings, evidence, decisions, notes and unresolved risks.</p>
              <p>The revised contract is your own Word file with only the accepted changes. If a change cannot be placed safely, it is left out and you are told why.</p></Feature>
          </div></div>
          <section id="oversight" className={wide + ' grid scroll-mt-8 gap-10 py-20 sm:py-28 lg:grid-cols-[1fr_1.4fr] lg:gap-20'}>
            <div><h2 className={h2}>It says when it is not sure</h2>
              <p className="mt-4 text-lg text-soft">Confidence comes from evidence, not from the model’s opinion of itself. Weak or conflicting evidence goes to a person, and an unfinished review is labelled as unfinished.</p></div>
            <div><h3 className="mb-1 font-semibold">Four ways a suggestion can arrive</h3><DispositionGuide /></div>
          </section>
          <section id="data" className="scroll-mt-0 bg-tint"><div className={wide + ' py-20 sm:py-24'}>
            <h2 className={h2}>What happens to your contract</h2>
            <dl className="mt-10 grid gap-x-12 gap-y-8 sm:grid-cols-2 lg:grid-cols-4">{[
              ['When you upload', 'The file is read in memory on the ClauseGuard server. No AI provider is involved.'],
              ['When you start a review', 'The contract’s text goes to Groq, an external AI provider. You are told first. The file name is not sent.'],
              ['Afterwards', 'ClauseGuard stores neither the contract nor the results. They stay in your browser tab until you close or reload it.'],
              ['What it is not', 'ClauseGuard gives no legal advice or approval. There is no sign-in, so use only contracts you are allowed to share.']].map(([t, d]) =>
              <div key={t} className="border-t-2 border-plum pt-4"><dt className="font-semibold">{t}</dt><dd className="mt-1.5 text-[0.9375rem] text-ink/80">{d}</dd></div>)}</dl></div></section>
        </div>
      </main>
      <footer><div className={wide + ' py-20 sm:py-24'}>
        <h2 className={h2 + ' max-w-xl'}>Try it on a contract you can share</h2>
        <p className="mt-4 mb-8 max-w-prose text-lg text-white/85">One Word file, up to 10 MB. A short agreement usually takes one to two minutes.</p><Launch />
        <div className="mt-20 flex flex-wrap items-center justify-between gap-x-8 gap-y-3 border-t border-white/20 pt-6 text-sm text-white/80">
          <span className="flex items-center gap-2.5 font-semibold text-white"><Logo size={22} />ClauseGuard AI</span><span>AI-assisted review for procurement and legal teams</span>
          <a href={source} className="py-1 underline decoration-white/40 underline-offset-4 hover:decoration-white">Source code</a></div></div></footer>
    </div>
  </>
}

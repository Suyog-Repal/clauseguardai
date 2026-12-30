import { useRef, useState } from 'react'
import { LockKeyhole, Upload, X } from 'lucide-react'
import { Button } from './ui/button'
import { ErrorState, Sheet } from './States'
import { fileSize, selectionError } from '../lib/files'
import { parseContract } from '../lib/api'
import { noSession, type SessionProps } from '../lib/session'
import { Workspace } from './Workspace'

export function DocumentPicker({ session, update }: SessionProps) {
  const input = useRef<HTMLInputElement>(null)
  const [file, setFile] = useState<File | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [dragging, setDragging] = useState(false)
  const [progress, setProgress] = useState<number | null>(null) // -1 while connecting
  const active = useRef<AbortController | null>(null)

  function reset(next: File | null = null) {
    active.current?.abort()
    active.current = null
    setFile(next)
    setError(null)
    setProgress(null)
    update(noSession)
  }

  async function submit(document: File) {
    const controller = new AbortController()
    active.current = controller
    setProgress(-1)
    setError(null)
    try {
      const parsed = await parseContract(document, controller.signal, setProgress)
      if (!controller.signal.aborted) {
        update({ contract: { file: document, parsed } }) // a review sends the original file again
      }
    } catch (err) {
      if (!controller.signal.aborted) setError(err instanceof Error ? err.message : 'Upload failed.')
    } finally {
      if (active.current === controller) {
        active.current = null
        setProgress(null)
      }
    }
  }

  function select(files: FileList) {
    const message = selectionError(files)
    if (message) {
      if (!session.contract) setFile(null)
      setError(message)
    } else reset(files.item(0))
  }

  return <>
    <input hidden type="file" accept=".docx" ref={input} aria-label="Contract document"
      onChange={e => {
        if (e.target.files?.length) select(e.target.files)
        e.target.value = ''
      }} />
    {session.contract ? <>
      {error && <div className="p-3"><ErrorState>{error}</ErrorState></div>}
      <Workspace key={session.contract.file.name + session.contract.file.lastModified + session.contract.file.size} session={session} update={update}
        file={session.contract.file} parsed={session.contract.parsed} replace={() => input.current?.click()} reset={() => reset()} />
    </> : <div className="grid gap-10 lg:grid-cols-[minmax(0,1fr)_18rem] lg:gap-16">
      <div>
        <h1 className="text-3xl leading-[1.08] font-semibold tracking-tight text-balance sm:text-5xl">Review a vendor contract</h1>
        <p className="mt-4 mb-7 max-w-prose text-soft">Compare it with your playbook, see suggested redlines in place, and decide what to change.</p>
        {error && <div className="mb-4"><ErrorState>{error}</ErrorState></div>}
        <section aria-label="Contract document" onDragOver={e => { e.preventDefault(); setDragging(true) }}
          onDragLeave={e => { if (!e.currentTarget.contains(e.relatedTarget as Node)) setDragging(false) }}
          onDrop={e => { e.preventDefault(); setDragging(false); if (progress === null) select(e.dataTransfer.files) }}
          className={'grid items-center gap-8 rounded-lg border-2 border-dashed p-6 transition-colors sm:grid-cols-[11rem_1fr] sm:p-9 ' + (dragging ? 'border-plum bg-tint' : 'border-[#c3b3ac] bg-paper/60')}>
          <Sheet className={'max-sm:hidden transition-transform ' + (dragging ? '-translate-y-1' : '-rotate-2')} />
          <div className="min-w-0">
            <h2 aria-live="polite" className="text-xl font-semibold wrap-anywhere">{file ? <bdi>{file.name}</bdi> : 'Drop your contract here'}</h2>
            <p role="status" className="mt-1 text-sm text-soft">{file ? fileSize(file.size) + ' · ' +
              (progress === null ? 'Selected locally' : progress < 0 ? 'Connecting to the API…' : progress === 100 ? 'Extracting clauses…' : 'Uploading ' + progress + '%')
              : 'One Word document (.docx)'}</p>
            {progress !== null ? <>
              <div role="progressbar" aria-label="Upload" aria-valuemin={0} aria-valuemax={100} aria-valuenow={progress < 0 ? undefined : progress} className="my-4 h-1.5 overflow-hidden rounded-xs bg-line">
                <span className={'block h-full bg-plum transition-[width] ' + (progress < 0 || progress === 100 ? 'motion-safe:animate-pulse' : '')} style={{ width: progress < 0 ? '12%' : Math.max(progress, 12) + '%' }} /></div>
              <Button variant="outline" onClick={() => reset()}>Cancel</Button>
            </> : <div className="mt-5 flex flex-wrap gap-2">
              {file && <Button onClick={() => submit(file)}><Upload />Upload and parse</Button>}
              <Button variant={file ? 'outline' : 'default'} onClick={() => input.current?.click()}>{file ? 'Change file' : 'Choose file'}</Button>
              {file && <Button variant="icon" aria-label="Remove file" onClick={() => reset()}><X /></Button>}
            </div>}
          </div>
        </section>
        <p className="mt-4 flex gap-2 text-sm text-soft"><LockKeyhole size={16} className="mt-0.5 shrink-0" aria-hidden />Uploads are parsed in memory and not saved. Nothing is sent to an AI provider until you start a review.</p>
      </div>
      <section className="border-line text-sm max-lg:border-t max-lg:pt-8 lg:border-l lg:pl-8"><h2 className="mb-4 text-base font-semibold">What happens next</h2>
        <ol className="space-y-5">{[['Read the contract', 'Clauses, tracked changes and removed text are laid out for you to check.'],
          ['Start the AI review', 'Each clause is compared with policy. You choose when, and can cancel.'],
          ['Decide on each redline', 'Suggestions show their evidence and checks. None is applied or approved for you.']].map(([t, d]) =>
          <li key={t}><h3 className="font-semibold">{t}</h3><p className="mt-0.5 text-soft">{d}</p></li>)}</ol></section>
    </div>}
  </>
}

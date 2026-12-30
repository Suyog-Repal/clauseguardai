import { useRef, useState } from 'react'
import { FileText, FolderOpen, LockKeyhole, Trash2, Upload } from 'lucide-react'
import { Button } from './ui/button'
import { ErrorState } from './States'
import { fileSize, selectionError } from '../lib/files'
import { parseContract, type ParsedContract } from '../lib/api'
import { Preview } from './Preview'

export function DocumentPicker({ onPreview }: { onPreview: (active: boolean) => void }) {
  const input = useRef<HTMLInputElement>(null)
  const [file, setFile] = useState<File | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [dragging, setDragging] = useState(false)
  const [result, setResult] = useState<ParsedContract | null>(null)
  const [progress, setProgress] = useState<number | null>(null) // -1 while connecting
  const active = useRef<AbortController | null>(null)

  function reset(next: File | null = null) {
    active.current?.abort()
    active.current = null
    setFile(next)
    setResult(null)
    setError(null)
    setProgress(null)
    onPreview(false)
  }

  async function submit(document: File) {
    const controller = new AbortController()
    active.current = controller
    setProgress(-1)
    setError(null)
    try {
      const parsed = await parseContract(document, controller.signal, setProgress)
      if (!controller.signal.aborted) {
        setResult(parsed)
        onPreview(true) // keep the file: a review sends the original again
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
      if (!result) setFile(null)
      setError(message)
    } else reset(files.item(0))
  }

  return <>
    <input hidden type="file" accept=".docx" ref={input} aria-label="Contract document"
      onChange={e => {
        if (e.target.files?.length) select(e.target.files)
        e.target.value = ''
      }} />
    {error && <div className="my-3"><ErrorState>{error}</ErrorState></div>}
    {result && file ? <Preview key={file.name + file.lastModified + file.size} result={result} file={file} replace={() => input.current?.click()} reset={() => reset()} /> :
    <section className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
    <div className="flex items-center justify-between gap-3 p-5 sm:px-7">
      <h2 className="font-semibold">Contract document</h2>
      <span className="rounded border border-slate-200 bg-slate-50 px-2 py-1 text-xs font-medium text-slate-600">DOCX only</span>
    </div>
    <div onDragOver={e => { e.preventDefault(); setDragging(true) }}
      onDragLeave={e => { if (!e.currentTarget.contains(e.relatedTarget as Node)) setDragging(false) }}
      onDrop={e => { e.preventDefault(); setDragging(false); if (progress === null) select(e.dataTransfer.files) }}
      className={'mx-5 mb-6 flex min-h-72 flex-col items-center justify-center gap-2 rounded-xl border-2 border-dashed p-5 text-center sm:mx-7 ' +
        (dragging ? 'border-blue-600 bg-blue-50' : 'border-[#c4d2e8] bg-[#f8faff]')}>
      <div aria-hidden className="relative mb-4">
        <div className="absolute inset-0 -rotate-12 rounded-lg border border-blue-200 bg-blue-100" />
        <div className="relative rounded-lg border border-blue-200 bg-white px-2 py-3 text-blue-600 shadow-sm">
          <FileText size={36} strokeWidth={1.5} />
        </div>
        <Upload className="absolute -right-3 -bottom-2 rounded-full bg-blue-700 p-1.5 text-white ring-2 ring-white" size={27} />
      </div>
      <h3 aria-live="polite" className="max-w-full text-lg font-semibold wrap-anywhere">
        {file ? <bdi>{file.name}</bdi> : 'Drop your contract here'}
      </h3>
      <p role="status" className="text-sm text-slate-600">{file ? fileSize(file.size) + ' · ' +
        (progress === null ? 'Selected locally' : progress < 0 ? 'Connecting to the API…' : progress === 100 ? 'Extracting clauses…' : 'Uploading ' + progress + '%')
        : 'Select a single Microsoft Word document (.docx)'}</p>
      {progress !== null ? <>
        <progress aria-label="Upload" max={100} value={progress < 0 ? undefined : progress} className="accent-blue-700" />
        <Button onClick={() => reset()}>Cancel</Button>
      </> :
      <div className="mt-3 flex flex-wrap justify-center gap-2">
        {file && <Button onClick={() => submit(file)}><Upload />Upload and parse</Button>}
        <Button variant={file ? 'ghost' : 'default'} className="h-10 w-auto px-3" onClick={() => input.current?.click()}><FolderOpen />{file ? 'Change file' : 'Choose file'}</Button>
        {file && <Button variant="ghost" aria-label="Remove file" onClick={() => reset()}><Trash2 /></Button>}
      </div>}
    </div>
    <p className="flex items-center gap-2 border-t border-slate-200 px-5 py-4 text-sm text-slate-600 sm:px-7">
      <LockKeyhole size={16} className="shrink-0" />Uploads are parsed in memory and not saved. Nothing is sent to an AI provider until you start a review.
    </p>
  </section>}
  </>
}


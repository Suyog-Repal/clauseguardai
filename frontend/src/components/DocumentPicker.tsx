import { useRef, useState } from 'react'
import { FileText, FolderOpen, LockKeyhole, Trash2, Upload } from 'lucide-react'
import { Button } from './ui/button'
import { ErrorState } from './States'
import { selectionError } from '../lib/files'

export function DocumentPicker() {
  const input = useRef<HTMLInputElement>(null)
  const [file, setFile] = useState<File | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [dragging, setDragging] = useState(false)

  function select(files: FileList) {
    const message = selectionError(files)
    setError(message)
    setFile(message ? null : files.item(0))
  }

  return <section className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
    <div className="flex items-center justify-between gap-3 p-5 sm:px-7">
      <h2 className="font-semibold">Contract document</h2>
      <span className="rounded border border-slate-200 bg-slate-50 px-2 py-1 text-xs font-medium text-slate-600">DOCX only</span>
    </div>
    <input hidden type="file" accept=".docx" ref={input} aria-label="Contract document"
      onChange={e => {
        if (e.target.files?.length) select(e.target.files)
        e.target.value = ''
      }} />
    <div onDragOver={e => { e.preventDefault(); setDragging(true) }}
      onDragLeave={e => { if (!e.currentTarget.contains(e.relatedTarget as Node)) setDragging(false) }}
      onDrop={e => { e.preventDefault(); setDragging(false); select(e.dataTransfer.files) }}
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
      <p className="text-sm text-slate-600">{file ? 'Selected locally. Upload and review are unavailable.' : 'Select a single Microsoft Word document (.docx)'}</p>
      {error && <ErrorState>{error}</ErrorState>}
      <div className="mt-3 flex gap-2">
        <Button onClick={() => input.current?.click()}><FolderOpen />{file ? 'Change file' : 'Choose file'}</Button>
        {file && <Button variant="ghost" aria-label="Remove file" onClick={() => setFile(null)}><Trash2 /></Button>}
      </div>
    </div>
    <p className="flex items-center gap-2 border-t border-slate-200 px-5 py-4 text-sm text-slate-600 sm:px-7">
      <LockKeyhole size={16} className="shrink-0" />Files stay on your device. Document upload is not enabled yet.
    </p>
  </section>
}


export function fileSize(bytes: number) {
  return bytes >= 1048576 ? (bytes / 1048576).toFixed(2) + ' MB' : Math.ceil(bytes / 1024) + ' KB'
}

export function selectionError(files: FileList): string | null {
  if (files.length !== 1) return 'Choose one document at a time.'
  const file = files.item(0)
  if (!file || !/\.docx$/i.test(file.name)) return 'Choose a Word document ending in .docx.'
  if (!file.size) return 'This document is empty. Choose another file.'
  return null
}


import type { Revision } from '../lib/api'

const labels: Record<Revision['kind'], string> = {
  insertion: 'Inserted',
  deletion: 'Deleted',
  move_to: 'Moved here',
  move_from: 'Moved away',
  paragraph_inserted: 'Paragraph break inserted',
  paragraph_joined: 'Paragraph break removed',
}

export function RevisionList({ revisions }: { revisions: Revision[] }) {
  return <ul className="mt-1.5 space-y-2 text-sm">
    {revisions.map((r, i) => {
      const Text = r.kind === 'deletion' || r.kind === 'move_from' ? 'del' : 'ins'
      return <li key={i} className="wrap-anywhere">
        <span className="font-semibold">{labels[r.kind]}</span>{' '}
        {r.text && <Text className={'font-doc text-base whitespace-pre-wrap ' + (Text === 'del' ? 'text-risk' : 'text-ink')}>{r.text}</Text>}
        {(r.author || r.date) && <span className="block text-xs text-soft">
          <bdi>{r.author ?? 'Unknown author'}</bdi>{r.date && ' · ' + r.date.slice(0, 10)}
        </span>}
      </li>
    })}
  </ul>
}

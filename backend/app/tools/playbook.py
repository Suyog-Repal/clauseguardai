"""Load playbooks and retrieve rules by exact ID or category."""
from collections.abc import Iterable
from pathlib import Path

from app.schemas.playbook import Playbook, PlaybookSummary, RetrievalResult

DEFAULT_DIR = Path(__file__).resolve().parent.parent / "playbooks"


class PlaybookStore:
    def __init__(self, playbooks: Iterable[Playbook]):
        self._playbooks: dict[str, Playbook] = {}
        for playbook in playbooks:
            if playbook.id in self._playbooks:
                raise ValueError(f"Duplicate playbook ID: {playbook.id}")
            self._playbooks[playbook.id] = playbook

    @classmethod
    def load(cls, directory: Path = DEFAULT_DIR) -> "PlaybookStore":
        """Fail at startup rather than evaluate contracts against a broken policy."""
        files = sorted(directory.glob("*.json"))
        if not files:
            raise ValueError(f"No playbooks found in {directory}")
        return cls(Playbook.model_validate_json(f.read_bytes()) for f in files)

    def get(self, playbook_id: str) -> Playbook | None:
        return self._playbooks.get(playbook_id)

    def summaries(self) -> list[PlaybookSummary]:
        return [PlaybookSummary(
            id=p.id, name=p.name, version=p.version, organization=p.organization,
            description=p.description, rule_count=len(p.rules),
            categories=list(dict.fromkeys(r.category for r in p.rules)),
        ) for p in self._playbooks.values()]


def retrieve_rules(playbook: Playbook, *, rule_ids: Iterable[str] = (),
                   categories: Iterable[str] = ()) -> RetrievalResult:
    """Return the union of matches in playbook order, without duplicates."""
    ids, wanted = list(dict.fromkeys(rule_ids)), list(dict.fromkeys(categories))
    return RetrievalResult(
        rules=[r for r in playbook.rules if r.id in ids or r.category in wanted],
        unmatched_rule_ids=[i for i in ids if all(r.id != i for r in playbook.rules)],
        unmatched_categories=[c for c in wanted if all(r.category != c for r in playbook.rules)],
    )

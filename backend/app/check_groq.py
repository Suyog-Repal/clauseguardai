"""Live check: python -m app.check_groq path/to/contract.docx

Sends the document text to Groq using the configured key. Prints no contract text.
"""
import asyncio
import sys
from pathlib import Path

from app.agents.groq import STRICT_MODELS, GroqClient
from app.config import Settings
from app.schemas.review import ReviewError, ReviewProgress
from app.services.review import review_contract
from app.tools.playbook import PlaybookStore


def show(event: ReviewProgress) -> None:
    print(f"  {event.step} {event.completed}/{event.total}" if event.total else f"  {event.step}")


async def main(path: Path) -> int:
    settings = Settings()
    store = PlaybookStore.load(settings.playbook_dir)
    playbook = store.get(store.summaries()[0].id)
    assert playbook
    try:
        async with GroqClient(settings) as client:
            print(f"model {client.model}: {'available' if await client.model_exists() else 'NOT AVAILABLE'}")
            print(f"strict structured output: {client.model in STRICT_MODELS}")
            report = await review_contract(path.read_bytes(), path.name, playbook, settings, client, show)
    except ReviewError as exc:
        print("FAILED:", exc.code)
        return 1
    print("review", report.status, [r.code for r in report.incomplete_reasons])
    for f in report.findings:
        print(f"{f.rule_id} {f.clause_id} {f.status.value} evidence={f.evidence_status} "
              f"confidence={f.extraction_confidence} escalated={f.requires_human_review}")
    for r in report.recommendations:
        print(f"{r.finding_id} {r.kind} validation={r.validation} "
              f"{[c.code for c in r.checks if c.outcome != 'passed']}")
    for call in (c for s in report.trace for c in s.calls):
        print(f"{call.agent}: {call.status} attempts={call.attempts} {call.latency_ms}ms "
              f"tokens={call.prompt_tokens}+{call.completion_tokens}")
    return 0 if report.status == "complete" else 2


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    sys.exit(asyncio.run(main(Path(sys.argv[1]))))

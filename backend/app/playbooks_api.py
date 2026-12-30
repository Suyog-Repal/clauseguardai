from fastapi import APIRouter

from app.schemas.playbook import Playbook, PlaybookSummary
from app.tools.playbook import PlaybookStore


class PlaybookNotFound(Exception):
    pass


def playbook_router(store: PlaybookStore) -> APIRouter:
    router = APIRouter(prefix="/api/v1/playbooks", tags=["playbooks"])

    @router.get("")
    async def list_playbooks() -> list[PlaybookSummary]:
        return store.summaries()

    @router.get("/{playbook_id}")
    async def get_playbook(playbook_id: str) -> Playbook:
        playbook = store.get(playbook_id)
        if playbook is None:
            raise PlaybookNotFound
        return playbook

    return router

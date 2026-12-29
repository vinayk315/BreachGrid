from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request

from breachgrid.assistant.service import Assistant, Explanation, Settings
from breachgrid.identity.access import requires
from breachgrid.identity.rules import Permission
from breachgrid.identity.service import Session

router = APIRouter(prefix="/api/v1")


def get_assistant(request: Request) -> Assistant:
    assistant: Assistant = request.app.state.assistant
    return assistant


@router.get("/assistant", dependencies=[Depends(requires(Permission.VIEW))])
def get_settings(assistant: Annotated[Assistant, Depends(get_assistant)]) -> Settings:
    return assistant.settings


@router.post("/alerts/{id}/explanation")
def explain_alert(
    id: UUID,
    session: Annotated[Session, Depends(requires(Permission.HANDLE_ALERTS))],
    assistant: Annotated[Assistant, Depends(get_assistant)],
) -> Explanation:
    return assistant.explain(str(id), session.user.id)

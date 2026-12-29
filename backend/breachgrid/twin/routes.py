from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request

from breachgrid.identity.access import requires
from breachgrid.identity.rules import Permission
from breachgrid.identity.service import Session
from breachgrid.twin.service import Asset, AssetChange, Twin

router = APIRouter(prefix="/api/v1/assets")


def get_twin(request: Request) -> Twin:
    twin: Twin = request.app.state.twin
    return twin


@router.patch("/{id}")
def update_asset(
    id: UUID,
    change: AssetChange,
    session: Annotated[Session, Depends(requires(Permission.EDIT_ASSETS))],
    twin: Annotated[Twin, Depends(get_twin)],
) -> Asset:
    return twin.update_asset(str(id), change, session.user.id)

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from sentinel.identity.access import COOKIE, get_identity, public, signed_in
from sentinel.identity.rules import Role
from sentinel.identity.service import Identity, Session, TooManyAttempts
from sentinel.platform.problems import Problem

router = APIRouter(prefix="/api/v1/session")


class SignIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str = Field(max_length=254, pattern=r"^[^@\s]+@[^@\s]+$")
    password: str = Field(min_length=1, max_length=256)


class UserOut(BaseModel):
    id: str
    name: str
    role: Role


class SessionOut(BaseModel):
    user: UserOut
    csrf_token: str
    expires_at: datetime


def _describe(session: Session) -> SessionOut:
    user = session.user
    return SessionOut(
        user=UserOut(id=user.id, name=user.name, role=user.role),
        csrf_token=session.csrf_token,
        expires_at=session.expires_at,
    )


@router.post("", dependencies=[Depends(public)])
def sign_in(
    body: SignIn, request: Request, response: Response, identity: Annotated[Identity, Depends(get_identity)]
) -> SessionOut:
    address = request.client.host if request.client else "unknown"
    try:
        session = identity.sign_in(body.email, body.password, address)
    except TooManyAttempts as limit:
        raise Problem(
            429, "Too many attempts. Wait and try again.", {"Retry-After": str(limit.retry_after)}
        ) from None
    if session is None:
        raise Problem(401, "The email or password is not correct.")
    # No Max-Age: the browser forgets the cookie when it closes. The server enforces both time limits.
    response.set_cookie(COOKIE, session.token, path="/", secure=True, httponly=True, samesite="strict")
    return _describe(session)


@router.get("")
def get_session(session: Annotated[Session, Depends(signed_in)]) -> SessionOut:
    return _describe(session)


@router.delete("", status_code=204)
def sign_out(
    response: Response,
    session: Annotated[Session, Depends(signed_in)],
    identity: Annotated[Identity, Depends(get_identity)],
) -> None:
    identity.sign_out(session)
    response.delete_cookie(COOKIE, path="/", secure=True, httponly=True, samesite="strict")

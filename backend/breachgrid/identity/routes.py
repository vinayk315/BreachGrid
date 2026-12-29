import hmac
import logging
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, Response
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, ConfigDict, Field

from breachgrid.identity.access import COOKIE, get_identity, public, signed_in
from breachgrid.identity.rules import Role
from breachgrid.identity.service import Identity, Session, TooManyAttempts
from breachgrid.identity.sso import CompanySignIn, SignInFailed
from breachgrid.platform.problems import Problem

log = logging.getLogger("breachgrid.identity")
router = APIRouter(prefix="/api/v1/session")

STATE_COOKIE = "__Host-company-sign-in"


class SignIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str = Field(max_length=254, pattern=r"^[^@\s]+@[^@\s]+$")
    password: str = Field(min_length=1, max_length=256)


class SignInMethods(BaseModel):
    password: bool
    company: str | None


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
    if not request.app.state.password_sign_in:
        raise Problem(403, "Use your company account to sign in.")
    address = _address(request)
    try:
        session = identity.sign_in(body.email, body.password, address)
    except TooManyAttempts as limit:
        raise Problem(
            429, "Too many attempts. Wait and try again.", {"Retry-After": str(limit.retry_after)}
        ) from None
    if session is None:
        raise Problem(401, "The email or password is not correct.")
    _give_cookie(response, session)
    return _describe(session)


@router.get("/methods", dependencies=[Depends(public)])
def sign_in_methods(request: Request) -> SignInMethods:
    sso: CompanySignIn | None = request.app.state.sso
    return SignInMethods(password=request.app.state.password_sign_in, company=sso.name if sso else None)


@router.get("/company", dependencies=[Depends(public)])
def start_company_sign_in(request: Request) -> RedirectResponse:
    """Sends the browser to the company's sign-in page."""
    sso = _company(request)
    try:
        address, state = sso.begin()
    except SignInFailed as error:
        return _back_to_sign_in(error)
    response = RedirectResponse(address, 303)
    # Lax, because the browser comes back from another site. It holds no secret: it ties the answer to this browser.
    response.set_cookie(
        STATE_COOKIE, state, max_age=600, path="/", secure=True, httponly=True, samesite="lax"
    )
    return response


@router.get("/company/callback", dependencies=[Depends(public)])
def finish_company_sign_in(
    request: Request,
    identity: Annotated[Identity, Depends(get_identity)],
    state: Annotated[str, Query(max_length=200)] = "",
    code: Annotated[str, Query(max_length=4000)] = "",
) -> RedirectResponse:
    sso = _company(request)
    try:
        if not state or not hmac.compare_digest(
            state.encode(), request.cookies.get(STATE_COOKIE, "").encode()
        ):
            raise SignInFailed("this browser did not start the sign-in")
        email = sso.finish(state, code)
    except SignInFailed as error:
        return _back_to_sign_in(error)
    session = identity.sign_in_company(email, _address(request))
    if session is None:
        return _back_to_sign_in(SignInFailed("no account for this person"), "no-account")
    response = RedirectResponse("/", 303)
    response.delete_cookie(STATE_COOKIE, path="/", secure=True, httponly=True, samesite="lax")
    _give_cookie(response, session)
    return response


def _company(request: Request) -> CompanySignIn:
    sso: CompanySignIn | None = request.app.state.sso
    if sso is None:
        raise Problem(404, "Company sign-in is not set up.")
    return sso


def _back_to_sign_in(error: SignInFailed, reason: str = "failed") -> RedirectResponse:
    log.warning("company sign-in failed", extra={"fields": {"cause": str(error)}})
    return RedirectResponse(f"/?company-sign-in={reason}", 303)


def _address(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _give_cookie(response: Response, session: Session) -> None:
    # No Max-Age: the browser forgets the cookie when it closes. The server enforces both time limits.
    response.set_cookie(COOKIE, session.token, path="/", secure=True, httponly=True, samesite="strict")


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

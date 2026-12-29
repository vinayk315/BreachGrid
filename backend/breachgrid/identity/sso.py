"""Company sign-in with OpenID Connect: authorization code flow with PKCE, state and nonce."""

import base64
import hashlib
import json
import secrets
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any

import jwt

from breachgrid.platform.settings import Settings

ALGORITHMS = (
    "RS256",
    "RS384",
    "RS512",
    "PS256",
    "ES256",
    "ES384",
    "EdDSA",
)  # signatures only, never a shared secret
WAIT = 600  # seconds a person may take on the company's page
MAX_WAITING = 1000
TIMEOUT = 10


class SignInFailed(Exception):
    """The reason is for the log. The person sees a general message."""


@dataclass(frozen=True)
class Waiting:
    nonce: str
    verifier: str
    expires: float


class CompanySignIn:
    def __init__(self, settings: Settings) -> None:
        self.name = settings.sso_name
        self._issuer = settings.sso_issuer
        self._client_id = settings.sso_client_id
        self._secret = settings.sso_client_secret.get_secret_value()
        self._return_to = settings.public_url.rstrip("/") + "/api/v1/session/company/callback"
        self._waiting: dict[str, Waiting] = {}
        self._lock = threading.Lock()
        self._keys: jwt.PyJWKClient | None = None

    def begin(self) -> tuple[str, str]:
        """The address of the company's page, and the state that must come back."""
        service = self._discover()
        state, nonce, verifier = (secrets.token_urlsafe(32) for _ in range(3))
        with self._lock:
            now = time.monotonic()
            self._waiting = {key: item for key, item in self._waiting.items() if item.expires > now}
            if len(self._waiting) >= MAX_WAITING:
                raise SignInFailed("too many unfinished sign-ins")
            self._waiting[state] = Waiting(nonce, verifier, now + WAIT)
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
        query = {
            "response_type": "code",
            "client_id": self._client_id,
            "redirect_uri": self._return_to,
            "scope": "openid email profile",
            "state": state,
            "nonce": nonce,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
        }
        address = service["authorization_endpoint"]
        return f"{address}{'&' if '?' in address else '?'}{urllib.parse.urlencode(query)}", state

    def finish(self, state: str, code: str) -> str:
        """The proven email address of the person who came back."""
        with self._lock:
            waiting = self._waiting.pop(state, None)  # each sign-in can finish once
        if waiting is None or waiting.expires <= time.monotonic():
            raise SignInFailed("unknown or expired state")
        if not code:
            raise SignInFailed("the company's service refused")
        service = self._discover()
        answer = _fetch(
            service["token_endpoint"],
            {
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": self._return_to,
                "client_id": self._client_id,
                "client_secret": self._secret,
                "code_verifier": waiting.verifier,
            },
        )
        claims = self._read_token(str(answer.get("id_token", "")), service["jwks_uri"])
        if not secrets.compare_digest(str(claims.get("nonce", "")).encode(), waiting.nonce.encode()):
            raise SignInFailed("wrong nonce")
        email = claims.get("email")
        # Without this, someone could claim another person's address at a service that does not check it.
        if not isinstance(email, str) or claims.get("email_verified") is not True:
            raise SignInFailed("the email address is missing or not verified")
        return email

    def _read_token(self, token: str, keys_address: str) -> dict[str, Any]:
        with self._lock:
            if self._keys is None:
                self._keys = jwt.PyJWKClient(keys_address, timeout=TIMEOUT)
            keys = self._keys
        try:
            claims: dict[str, Any] = jwt.decode(
                token,
                keys.get_signing_key_from_jwt(token).key,
                algorithms=list(ALGORITHMS),
                audience=self._client_id,
                issuer=self._issuer,
                leeway=60,
                options={"require": ["exp", "iat", "iss", "aud", "sub"]},
            )
        except jwt.PyJWTError as error:
            raise SignInFailed(f"bad token: {type(error).__name__}") from None
        # With several audiences, the token must have been issued for this application.
        if claims.get("azp", self._client_id) != self._client_id:
            raise SignInFailed("the token is for another application")
        return claims

    def _discover(self) -> dict[str, str]:
        found = _fetch(self._issuer.rstrip("/") + "/.well-known/openid-configuration")
        if found.get("issuer") != self._issuer:
            raise SignInFailed("the service names another issuer")
        needed = ("authorization_endpoint", "token_endpoint", "jwks_uri")
        addresses = {name: str(found.get(name, "")) for name in needed}
        plain = self._issuer.startswith("http://")  # allowed only on this computer, see Settings
        if not all(address.startswith("https://") or (plain and address) for address in addresses.values()):
            raise SignInFailed("the service has an address without https")
        return addresses


def _fetch(address: str, form: dict[str, str] | None = None) -> dict[str, Any]:
    data = urllib.parse.urlencode(form).encode() if form else None
    try:
        with urllib.request.urlopen(address, data, timeout=TIMEOUT) as response:  # noqa: S310
            answer = json.loads(response.read(1024 * 1024))
    except urllib.error.HTTPError as error:
        error.close()
        raise SignInFailed(f"the company's service answered {error.code}") from None
    except (OSError, ValueError) as error:
        raise SignInFailed(f"the company's service cannot be reached: {type(error).__name__}") from None
    if not isinstance(answer, dict):
        raise SignInFailed("unexpected answer")
    return answer

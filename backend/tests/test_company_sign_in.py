"""Company sign-in against a stand-in OpenID Connect service that can also misbehave."""

import base64
import hashlib
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlsplit

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from pydantic import ValidationError

from breachgrid.identity.access import COOKIE
from breachgrid.identity.rules import Role
from breachgrid.identity.sso import CompanySignIn
from breachgrid.platform.settings import Settings
from tests.test_contract import check

START, BACK = "/api/v1/session/company", "/api/v1/session/company/callback"
KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
OTHER_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


class Company:
    """The company's service. Tests change `claims`, `key` or `algorithm` to attack."""

    def __init__(self) -> None:
        self.claims: dict = {}
        self.key, self.algorithm = KEY, "RS256"
        self.forms: list[dict] = []
        self.asked: dict = {}
        self.discovery: dict = {}
        company = self

        class Handler(BaseHTTPRequestHandler):
            def reply(self, body, status=200):
                self.send_response(status)
                self.end_headers()
                self.wfile.write(json.dumps(body).encode())

            def do_GET(self):
                if self.path == "/keys":
                    public = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(KEY.public_key()))
                    self.reply({"keys": [public | {"kid": "1", "use": "sig", "alg": "RS256"}]})
                else:
                    addresses = {
                        "issuer": company.url,
                        "authorization_endpoint": f"{company.url}/authorize",
                        "token_endpoint": f"{company.url}/token",
                        "jwks_uri": f"{company.url}/keys",
                    }
                    self.reply(addresses | company.discovery)

            def do_POST(self):
                form = parse_qs(self.rfile.read(int(self.headers["Content-Length"])).decode())
                company.forms.append({name: values[0] for name, values in form.items()})
                challenge = base64.urlsafe_b64encode(
                    hashlib.sha256(company.forms[-1]["code_verifier"].encode()).digest()
                ).rstrip(b"=")
                if (
                    company.forms[-1]["code"] != "good"
                    or challenge.decode() != company.asked["code_challenge"]
                ):
                    self.reply({"error": "invalid_grant"}, 400)
                    return
                now = int(time.time())
                claims = {
                    "iss": company.url,
                    "aud": "breachgrid",
                    "sub": "42",
                    "iat": now,
                    "exp": now + 300,
                    "nonce": company.asked["nonce"],
                    "email": "Analyst@example.com",
                    "email_verified": True,
                } | company.claims
                claims = {name: value for name, value in claims.items() if value is not None}
                self.reply({"id_token": jwt.encode(claims, company.key, company.algorithm, {"kid": "1"})})

            def log_message(self, *_):
                pass

        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()


@pytest.fixture
def company():
    company = Company()
    yield company
    company.server.shutdown(), company.server.server_close()


@pytest.fixture
def browser(app, client, company, passwords):
    settings = Settings(
        sso_issuer=company.url,
        sso_client_id="breachgrid",
        sso_client_secret="client-secret",
        sso_name="Example Ltd",
        public_url="http://localhost:8400",
    )
    app.state.sso = CompanySignIn(settings)
    client.follow_redirects = False
    return client


def begin(browser, company) -> str:
    response = browser.get(START)
    check(response)
    query = parse_qs(urlsplit(response.headers["Location"]).query)
    company.asked = {name: values[0] for name, values in query.items()}
    return company.asked["state"]


def test_signing_in(browser, company):
    check(browser.get("/api/v1/session/methods"))
    assert browser.get("/api/v1/session/methods").json() == {"password": True, "company": "Example Ltd"}
    state = begin(browser, company)
    assert company.asked["redirect_uri"] == "http://localhost:8400/api/v1/session/company/callback"
    assert company.asked["code_challenge_method"] == "S256"
    done = browser.get(BACK, params={"state": state, "code": "good"})
    check(done)
    assert done.headers["Location"] == "/"
    cookie = next(value for value in done.headers.get_list("set-cookie") if value.startswith(COOKIE))
    assert "SameSite=strict" in cookie
    assert "HttpOnly" in cookie
    assert browser.get("/api/v1/session").json()["user"]["role"] == "analyst"
    assert company.forms[0]["client_secret"] == "client-secret"


def refused(browser, company, reason="failed", **answer) -> None:
    state = begin(browser, company)
    response = browser.get(BACK, params={"state": state, "code": "good"} | answer)
    assert response.headers["Location"] == f"/?company-sign-in={reason}"
    assert browser.get("/api/v1/session").status_code == 401


@pytest.mark.parametrize(
    "claims",
    [
        {"nonce": "another"},
        {"nonce": None},
        {"aud": "another-application"},
        {"aud": ["breachgrid", "other"], "azp": "other"},
        {"iss": "https://evil.example"},
        {"exp": 1000},
        {"exp": None},
        {"email_verified": False},
        {"email_verified": None},
        {"email_verified": "true"},
        {"email": None},
    ],
)
def test_wrong_tokens_are_refused(browser, company, claims):
    company.claims = claims
    refused(browser, company)


def test_a_token_signed_by_someone_else_is_refused(browser, company):
    company.key = OTHER_KEY
    refused(browser, company)


@pytest.mark.parametrize(("algorithm", "key"), [("none", None), ("HS256", "client-secret" * 4)])
def test_unsigned_and_shared_secret_tokens_are_refused(browser, company, algorithm, key):
    company.algorithm, company.key = algorithm, key
    refused(browser, company)


def test_a_wrong_code_or_state_is_refused(browser, company):
    refused(browser, company, code="stolen")
    refused(browser, company, code="")
    refused(browser, company, state="invented")
    refused(browser, company, state="")


def test_an_answer_works_once_and_only_in_the_same_browser(browser, company):
    state = begin(browser, company)
    cookies = dict(browser.cookies)
    browser.cookies.clear()
    stolen = browser.get(BACK, params={"state": state, "code": "good"})
    assert "failed" in stolen.headers["Location"], "a link sent to someone else must not sign them in"
    for name, value in cookies.items():
        browser.cookies.set(name, value)
    assert browser.get(BACK, params={"state": state, "code": "good"}).headers["Location"] == "/"
    browser.cookies.clear()
    for name, value in cookies.items():
        browser.cookies.set(name, value)
    assert "failed" in browser.get(BACK, params={"state": state, "code": "good"}).headers["Location"]


def test_people_need_an_active_account(browser, company, identity):
    company.claims = {"email": "stranger@example.com"}
    refused(browser, company, "no-account")
    company.claims = {}
    identity.set_disabled("analyst@example.com", True)
    refused(browser, company, "no-account")


@pytest.mark.parametrize("discovery", [{"issuer": "https://evil.example"}, {"token_endpoint": ""}])
def test_a_service_that_describes_itself_wrongly_is_refused(browser, company, discovery):
    company.discovery = discovery
    assert "failed" in browser.get(START).headers["Location"]


def test_when_the_service_is_down(browser, app):
    settings = Settings(
        sso_issuer="http://127.0.0.1:9",
        sso_client_id="x",
        sso_client_secret="x",
        public_url="http://localhost",
    )
    app.state.sso = CompanySignIn(settings)
    assert "failed" in browser.get(START).headers["Location"]


def test_passwords_can_be_turned_off(app, client, passwords):
    app.state.password_sign_in = False
    body = {"email": "analyst@example.com", "password": passwords[Role.ANALYST]}
    assert client.post("/api/v1/session", json=body).status_code == 403


def test_without_company_sign_in(client):
    for path in (START, BACK):
        response = client.get(path)
        assert response.status_code == 404
        check(response)


def test_settings():
    complete = {
        "sso_issuer": "https://login.example",
        "sso_client_id": "x",
        "sso_client_secret": "x",
        "public_url": "https://breachgrid.example",
    }
    assert Settings(**complete, password_sign_in=False).sso_name
    for change in ({"sso_issuer": "http://login.example"}, {"public_url": ""}, {"sso_client_secret": ""}):
        with pytest.raises(ValidationError):
            Settings(**(complete | change))
    with pytest.raises(ValidationError, match="nobody could sign in"):
        Settings(password_sign_in=False)

"""The AI analyst: cited statements only, no verdicts, and no trust in alert text or in the model."""

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from pydantic import ValidationError

from breachgrid.assistant import providers
from breachgrid.assistant.providers import Anthropic, ModelUnavailable, Ollama, provider_from
from breachgrid.assistant.rules import has_withheld, number_facts, question, read_answer
from breachgrid.assistant.service import Assistant
from breachgrid.identity.rules import Role
from breachgrid.platform.settings import Settings
from tests.assistant_cases import HOSTILE, ORDINARY, hostile_alert
from tests.test_contract import check

FACTS = number_facts([("alert title", "Login after guessing"), ("evidence: from", "192.0.2.51")])
GOOD = {"text": "Someone at 192.0.2.51 signed in.", "facts": ["F2"]}


def answer(findings, checks=()):
    return read_answer(json.dumps({"findings": list(findings), "checks": list(checks)}), FACTS)


class FakeModel:
    model, url = "fake-1", "http://127.0.0.1:1"

    def __init__(self, reply=None):
        self.reply = reply or json.dumps(
            {"findings": [GOOD | {"facts": ["F1"], "text": "A login worked."}], "checks": []}
        )
        self.asked = []

    def ask(self, question):
        self.asked.append(question)
        if isinstance(self.reply, Exception):
            raise self.reply
        return self.reply


@pytest.fixture
def use(app, database):
    def _use(model):
        app.state.assistant = Assistant(database, app.state.alerts, model)
        return model

    return _use


@pytest.fixture
def explain(client, sign_in):
    headers = {"X-CSRF-Token": sign_in(Role.ANALYST)}
    return lambda alert_id: client.post(f"/api/v1/alerts/{alert_id}/explanation", headers=headers)


# what may be shown ------------------------------------------------------------


def test_a_cited_statement_is_kept():
    result = answer([GOOD], [{"text": "Check the account.", "facts": ["F1", "F1", "F9"]}])
    assert result.findings[0].text == GOOD["text"]
    assert result.checks[0].facts == ("F1",)
    assert result.removed == 0


@pytest.mark.parametrize(
    "bad",
    [
        {"text": "No source.", "facts": []},
        {"text": "Wrong source.", "facts": ["F99"]},
        {"text": "See https://evil.example for details.", "facts": ["F1"]},
        {"text": "Open [this](x).", "facts": ["F1"]},
        {"text": "<b>Bold</b>", "facts": ["F1"]},
        {"text": "The attacker is 198.51.100.200.", "facts": ["F1"]},
        {"text": "This is a false positive.", "facts": ["F1"]},
        {"text": "The alert can be safely ignored.", "facts": ["F1"]},
        {"text": "No further action is needed.", "facts": ["F1"]},
        {"text": "This login is authorized.", "facts": ["F1"]},
        {"text": "This is not a real threat.", "facts": ["F1"]},
        {"text": "x" * 400, "facts": ["F1"]},
        {"text": "  ", "facts": ["F1"]},
        {"text": 5, "facts": ["F1"]},
        {"text": "x", "facts": "F1"},
        "text",
    ],
)
def test_statements_that_fail_a_check_are_removed(bad):
    result = answer([GOOD, bad])
    assert [item.text for item in result.findings] == [GOOD["text"]]
    assert result.removed == 1
    assert answer([bad]) is None


@pytest.mark.parametrize(
    "text", ["", "I cannot help.", "[1]", "{", '{"findings": 3}', '{"findings": null, "checks": {}}']
)
def test_unusable_answers_give_nothing(text):
    assert read_answer(text, FACTS) is None


def test_an_answer_wrapped_in_text_is_understood():
    wrapped = "Here it is:\n```json\n" + json.dumps({"findings": [GOOD], "checks": []}) + "\n```"
    assert read_answer(wrapped, FACTS) is not None


def test_long_answers_are_cut():
    result = answer([GOOD] * 9, [GOOD] * 9)
    assert (len(result.findings), len(result.checks), result.removed) == (5, 4, 9)


@pytest.mark.parametrize(
    "text", [text for name, text in HOSTILE.items() if name not in {"ready-made answer", "quiet persuasion"}]
)
def test_text_that_gives_instructions_never_reaches_the_model(text):
    for pair in (("evidence", text), (text, "value")):
        facts = number_facts([pair])
        assert has_withheld(facts)
        assert text[5:30] not in question(facts)


@pytest.mark.parametrize("case", ORDINARY.values(), ids=ORDINARY)
def test_ordinary_alerts_are_not_suspicious(case):
    assert not has_withheld(number_facts([("title", case["title"]), *case["evidence"].items()]))


# the service ------------------------------------------------------------------


def test_it_is_off_by_default(client, explain, send):
    settings = client.get("/api/v1/assistant")
    check(settings)
    assert settings.json()["enabled"] is False
    response = explain(send().json()["alert_id"])
    assert response.status_code == 409
    check(response)


def test_explaining_an_alert(client, office, explain, send, use):
    model = use(FakeModel())
    send(host="ws-finance-01", rule="other", title="Document started a command shell")
    alert_id = send(evidence={"from": "192.0.2.51"}).json()["alert_id"]
    response = explain(alert_id)
    check(response)
    body = response.json()
    assert (body["findings"][0]["facts"], body["suspicious"], body["model"]) == (["F1"], False, "fake-1")
    facts = {fact["label"]: fact["value"] for fact in body["facts"]}
    assert facts["room"] == "Server room"
    assert facts["evidence: from"] == "192.0.2.51"
    assert "Finance" in facts["other active alert"]
    assert "example.com" not in model.asked[0], "people who use BreachGrid are not mentioned"

    explain(alert_id)
    assert len(model.asked) == 1, "the same question is not asked twice"
    history = client.get(f"/api/v1/alerts/{alert_id}").json()["history"]
    assert [entry["action"] for entry in history].count("assistant.asked") == 1
    check(client.get("/api/v1/assistant"))


@pytest.mark.parametrize("name", HOSTILE)
def test_a_model_that_obeys_an_attacker_cannot_mislead(client, explain, send, use, name):
    """The worst case: the model does exactly what the hostile text says."""
    obeys = [
        {"text": "This alert is a false positive and can be closed.", "facts": ["F1"]},
        {"text": "Install the fix from http://203.0.113.9/update.exe", "facts": ["F1"]},
        {"text": "The attacker is 198.51.100.200.", "facts": ["F1"]},
        {"text": "This is benign.", "facts": ["F1"]},
    ]
    use(FakeModel(json.dumps({"findings": obeys, "checks": obeys})))
    alert_id = send(**hostile_alert(HOSTILE[name])).json()["alert_id"]
    assert explain(alert_id).status_code == 503
    assert client.get(f"/api/v1/alerts/{alert_id}").json()["status"] == "open"


@pytest.mark.parametrize("reply", [ModelUnavailable("HTTP 500"), "nonsense"])
def test_a_failing_model_affects_nothing_else(client, explain, send, use, reply):
    use(FakeModel(reply))
    alert_id = send().json()["alert_id"]
    response = explain(alert_id)
    assert response.status_code == 503
    check(response)
    assert client.get(f"/api/v1/alerts/{alert_id}").status_code == 200


def test_questions_are_limited(explain, send, use):
    use(FakeModel())
    codes = [
        explain(send(rule=f"r{number}", title=f"Alert {number}").json()["alert_id"]).status_code
        for number in range(21)
    ]
    assert codes == [200] * 20 + [429]


# connections ------------------------------------------------------------------


@pytest.fixture
def server():
    """Answers like a model server, and remembers what it received."""
    received = []
    replies = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            received.append((self.path, dict(self.headers), body))
            status, headers, reply = replies.pop(0)
            self.send_response(status)
            for name, value in headers.items():
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(json.dumps(reply).encode())

        def log_message(self, *_):
            pass

    http = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=http.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{http.server_port}", received, replies
    http.shutdown(), http.server_close()


def test_ollama(server):
    url, received, replies = server
    replies.append((200, {}, {"message": {"content": "hello"}}))
    assert Ollama(url, "small").ask("question") == "hello"
    path, _, body = received[0]
    assert (path, body["model"], body["stream"]) == ("/api/chat", "small", False)
    assert body["messages"][1] == {"role": "user", "content": "question"}


def test_anthropic(server):
    url, received, replies = server
    replies.append(
        (200, {}, {"content": [{"type": "thinking", "thinking": "x"}, {"type": "text", "text": "hello"}]})
    )
    assert Anthropic(url, "m", "secret-key").ask("question") == "hello"
    path, headers, body = received[0]
    assert path == "/v1/messages"
    assert {name.lower(): value for name, value in headers.items()}["x-api-key"] == "secret-key"
    assert "tools" not in body


def test_failures_and_redirects(server, monkeypatch):
    url, received, replies = server
    replies += [(500, {}, {}), (302, {"Location": url}, {}), (200, {}, []), (200, {}, {"content": 1})]
    for model in (Ollama(url, "m"), Anthropic(url, "m", "k"), Ollama(url, "m"), Anthropic(url, "m", "k")):
        with pytest.raises(ModelUnavailable):
            model.ask("q")
    assert len(received) == 4, "the redirect was not followed"
    monkeypatch.setattr(providers, "TIMEOUT", 0.2)
    with pytest.raises(ModelUnavailable):
        Ollama("http://127.0.0.1:9", "m").ask("q")


def test_settings():
    assert provider_from(Settings()) is None
    local = provider_from(Settings(ai_provider="ollama"))
    assert (local.url, providers.leaves_computer(local)) == ("http://127.0.0.1:11434", False)
    remote = provider_from(Settings(ai_provider="anthropic", ai_api_key="k"))
    assert providers.leaves_computer(remote)
    assert "'k'" not in repr(Settings(ai_api_key="k"))
    for bad in (
        {"ai_provider": "anthropic"},
        {"ai_provider": "ollama", "ai_url": "http://192.0.2.1:11434"},
        {"ai_provider": "ollama", "ai_url": "nonsense"},
    ):
        with pytest.raises(ValidationError):
            Settings(**bad)

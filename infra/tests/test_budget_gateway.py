"""No-network tests for the opt-in live QA spending guard."""

from concurrent.futures import ThreadPoolExecutor
import hashlib
import importlib.util
import json
from pathlib import Path
import wave
from types import SimpleNamespace
from fastapi.testclient import TestClient
import httpx
import pytest

PATH = Path(__file__).resolve().parents[1] / "live_budget_gateway.py"
spec = importlib.util.spec_from_file_location("budget_gateway", PATH)
gateway = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gateway)
KEY = "fixture-key-never-sent-to-network"
PROMPT = "private-fixture-prompt"


def payload(**changes):
    return {"model": gateway.CHAT_MODEL, "messages": [{"role": "user", "content": PROMPT}], **changes}


def client(tmp_path, handler, **kwargs):
    ledger = gateway.Ledger(tmp_path / "budget.json")
    app = gateway.create_app(KEY, ledger, transport=httpx.MockTransport(handler), **kwargs)
    return TestClient(app, headers={"Authorization": "Bearer " + KEY}), ledger


def test_limits_reject_before_upstream(tmp_path):
    calls = []

    def upstream(request):
        calls.append(request)
        return httpx.Response(200, json={})

    c, ledger = client(tmp_path, upstream)
    with c:
        assert (
            c.post(
                "/v1/chat/completions", json=payload(), headers={"Authorization": "Bearer wrong"}
            ).status_code
            == 401
        )
        for invalid in [
            payload(model="other"),
            payload(n=2),
            payload(n=True),
            payload(max_completion_tokens=2001),
            payload(modalities=["audio"]),
            payload(tools=[{"type": "web_search"}]),
            payload(service_tier="priority"),
            payload(stream="true"),
            payload(stream=True, stream_options=None),
            payload(max_tokens=1, max_completion_tokens=2),
            payload(tools=None),
        ]:
            assert c.post("/v1/chat/completions", json=invalid).status_code == 400
        assert c.post("/v1/responses", json=payload()).status_code == 404
        assert c.post("/v1/chat/completions", content=b"x" * (gateway.MAX_CHAT_BYTES + 1)).status_code == 413
    assert calls == [] and ledger.summary()["requests"] == 0


def test_output_cap_pricing_and_private_ledger(tmp_path):
    def upstream(request):
        data = json.loads(request.content)
        assert request.url == "https://api.openai.com/v1/chat/completions"
        assert request.headers["Authorization"] == "Bearer " + KEY
        assert data["max_completion_tokens"] == 2000 and data["service_tier"] == "default"
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": "private-answer"}}],
                "usage": {
                    "prompt_tokens": 1000,
                    "completion_tokens": 100,
                    "prompt_tokens_details": {"cached_tokens": 500},
                },
            },
        )

    c, ledger = client(tmp_path, upstream)
    with c:
        assert c.post("/v1/chat/completions", json=payload()).status_code == 200
    data = json.loads(ledger.path.read_text())
    assert data["requests"][0]["charged_microusd"] == 410
    assert ledger.summary()["reserved_or_spent_usd"] == 0.000410
    assert all(value not in ledger.path.read_text() for value in [KEY, PROMPT, "private-answer"])
    assert ledger.path.stat().st_mode & 0o777 == 0o600


class Chunks(httpx.AsyncByteStream):
    def __init__(self, parts):
        self.parts = parts

    async def __aiter__(self):
        for chunk in self.parts:
            yield chunk


def test_stream_unchanged_and_split_usage_settled(tmp_path):
    chunks = [
        b'data: {"choices":[{"delta":{"content":"Hello"}}]}\n\n',
        b'data: {"usage":{"prompt_to',
        b'kens":100,"completion_tokens":10}}\n\n',
        b"data: [DONE]\n\n",
    ]

    def upstream(request):
        assert json.loads(request.content)["stream_options"]["include_usage"] is True
        return httpx.Response(200, stream=Chunks(chunks), headers={"Content-Type": "text/event-stream"})

    c, ledger = client(tmp_path, upstream)
    with c:
        response = c.post("/v1/chat/completions", json=payload(stream=True))
    assert response.content == b"".join(chunks)
    assert ledger.summary()["reserved_or_spent_usd"] == 0.000056


@pytest.mark.parametrize("response", ["missing", "error", "network"])
def test_unknown_usage_errors_keep_reservation(tmp_path, response):
    def upstream(request):
        if response == "network":
            raise httpx.ConnectError("Do not expose upstream details")
        return httpx.Response(400 if response == "error" else 200, json={"error": "fixture"})

    c, ledger = client(tmp_path, upstream)
    with c:
        result = c.post("/v1/chat/completions", json=payload())
    assert result.status_code == {"missing": 200, "error": 400, "network": 502}[response]
    row = json.loads(ledger.path.read_text())["requests"][0]
    assert row["charged_microusd"] == row["reserved_microusd"] > 0


def test_concurrent_reservations_budget_and_restart(tmp_path):
    path = tmp_path / "budget.json"

    def reserve(_):
        try:
            return gateway.Ledger(path).reserve(gateway.CHAT_MODEL, 500_000)
        except gateway.BudgetExceeded:
            return None

    with ThreadPoolExecutor(max_workers=12) as pool:
        accepted = list(pool.map(reserve, range(20)))
    assert sum(value is not None for value in accepted) == 4
    assert gateway.Ledger(path).summary()["reserved_or_spent_usd"] == 2
    calls = []
    c = TestClient(
        gateway.create_app(
            KEY, gateway.Ledger(path), transport=httpx.MockTransport(lambda r: calls.append(r))
        )
    )
    with c:
        result = c.post("/v1/chat/completions", json=payload(), headers={"Authorization": "Bearer " + KEY})
    assert result.status_code == 429 and not calls


def test_corrupt_ledger_fails_closed(tmp_path):
    c, ledger = client(tmp_path, lambda r: pytest.fail("unexpected upstream"))
    ledger.path.write_text("corrupted")
    with c:
        assert c.post("/v1/chat/completions", json=payload()).status_code == 503


def test_audio_exact_fixture_and_half_dollar_reserve(tmp_path):
    audio = b"known-short-fixture"
    calls = []

    def upstream(request):
        calls.append(request)
        assert audio in request.content
        return httpx.Response(200, json={"text": "fixture transcript"})

    c, ledger = client(tmp_path, upstream, audio_hashes=[hashlib.sha256(audio).hexdigest()])
    with c:
        assert (
            c.post(
                "/v1/audio/transcriptions",
                data={"model": gateway.AUDIO_MODEL},
                files={"file": ("fixture.wav", b"different", "audio/wav")},
            ).status_code
            == 400
        )
        result = c.post(
            "/v1/audio/transcriptions",
            data={"model": gateway.AUDIO_MODEL},
            files={"file": ("fixture.wav", audio, "audio/wav")},
        )
    assert result.status_code == 200 and len(calls) == 1
    assert ledger.summary()["reserved_or_spent_usd"] == 0.5


def test_audio_disabled_by_default(tmp_path):
    c, ledger = client(tmp_path, lambda r: pytest.fail("unexpected upstream"))
    with c:
        assert c.post("/v1/audio/transcriptions").status_code == 403
    assert ledger.summary()["requests"] == 0


def test_interrupted_stream_retains_reservation(tmp_path):
    class BrokenStream(httpx.AsyncByteStream):
        async def __aiter__(self):
            yield b'data: {"choices":[]}\n\n'
            raise httpx.ReadError("stream interrupted")

    c, ledger = client(tmp_path, lambda request: httpx.Response(200, stream=BrokenStream()))
    with c, pytest.raises(Exception):
        c.post("/v1/chat/completions", json=payload(stream=True))
    row = json.loads(ledger.path.read_text())["requests"][0]
    assert row["charged_microusd"] == row["reserved_microusd"] > 0


def test_untrusted_usage_cannot_refund_reservation():
    for usage in [
        None,
        {"prompt_tokens": -1, "completion_tokens": 1},
        {"prompt_tokens": 1, "completion_tokens": 1, "prompt_tokens_details": {"cached_tokens": 2}},
        {"prompt_tokens": 1, "completion_tokens": 1, "prompt_tokens_details": [1]},
        {"prompt_tokens": True, "completion_tokens": 1},
    ]:
        assert gateway.valid_usage({"usage": usage}) is None


def test_audio_fixture_duration_is_decoded_before_whitelisting(tmp_path, monkeypatch):
    short = tmp_path / "short.wav"
    with wave.open(str(short), "wb") as output:
        output.setnchannels(1)
        output.setsampwidth(2)
        output.setframerate(16000)
        output.writeframes(b"\0" * 32000)
    assert gateway.audio_fixture_hash(short) == hashlib.sha256(short.read_bytes()).hexdigest()
    native = tmp_path / "native.webm"
    native.write_bytes(b"native-webm-fixture")
    with pytest.raises(ValueError, match="decoder"):
        gateway.audio_fixture_hash(native)

    def decoded(arguments, **kwargs):
        assert arguments[arguments.index("-t") + 1] == "31"
        return SimpleNamespace(returncode=0, stdout=b"\0" * (32000 * 6))

    monkeypatch.setattr(gateway.subprocess, "run", decoded)
    assert (
        gateway.audio_fixture_hash(native, "fixture-decoder")
        == hashlib.sha256(native.read_bytes()).hexdigest()
    )
    monkeypatch.setattr(
        gateway.subprocess,
        "run",
        lambda *args, **kwargs: SimpleNamespace(returncode=0, stdout=b"\0" * (32000 * 31)),
    )
    with pytest.raises(ValueError, match="30 seconds"):
        gateway.audio_fixture_hash(native, "fixture-decoder")

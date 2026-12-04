import hashlib
import io
import time
import pytest
from fastapi.testclient import TestClient
from PIL import Image
from riskdesk.api import app
from riskdesk import store
from riskdesk.config import settings


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "database_url", "sqlite:///" + str(tmp_path / "api.db"))
    monkeypatch.setattr(settings, "data_dir", str(tmp_path / "data"))
    monkeypatch.setattr(settings, "session_secret", "test-secret-for-session-only-1234567890")
    monkeypatch.setattr(settings, "keycloak_client_secret", "test-client-secret")
    monkeypatch.setattr(settings, "openai_api_key", "")
    store.reset_engine()
    store.migrate()
    store.seed_demo()
    with store.transaction() as s:
        s.add(
            store.LoginSession(
                id=hashlib.sha256(b"test-session").hexdigest(),
                user_id=settings.demo_user_id,
                csrf="test-csrf",
                expires=time.time() + 300,
            )
        )
    with TestClient(app) as c:
        c.cookies.set("riskdesk_session", "test-session")
        c.headers["X-CSRF-Token"] = "test-csrf"
        yield c
    store.reset_engine()


def test_session_and_csrf_are_required(client):
    assert client.get("/api/me").status_code == 200
    client.headers.pop("X-CSRF-Token")
    assert client.post("/api/demo/reset").status_code == 403
    client.cookies.clear()
    assert client.get("/api/dashboard").status_code == 401
    assert client.get("/api/auth/callback?code=forged&state=wrong").status_code == 401


def test_backtest_benchmark_is_owned_and_aligned(client, monkeypatch):
    from riskdesk import providers

    dates = ["2025-01-02", "2025-01-03", "2025-04-02"]
    with store.transaction() as session:
        for identifier, owner in [("owned", settings.demo_user_id), ("private", "another-user")]:
            session.add(
                store.Artifact(
                    id=identifier,
                    user_id=owner,
                    payload={
                        "analysis_kind": "backtest",
                        "snapshot_id": "portfolio",
                        "data": {"dates": dates},
                    },
                )
            )
    market = {
        "dates": ["2025-01-02", "2025-01-04", "2025-04-02"],
        "prices": {"SPY": [200, 210, 220]},
        "snapshot_id": "portfolio",
        "source": "Test fixture",
    }
    monkeypatch.setattr(providers, "snapshot_by_id", lambda _: market)

    def fetch(symbols, start, end):
        assert (symbols, start, end) == (["BND"], dates[0], dates[-1])
        return {
            **market,
            "dates": dates,
            "prices": {"BND": [50, 49, 52]},
            "snapshot_id": "benchmark",
            "delivery_source": "cache",
        }

    monkeypatch.setattr(providers, "market_prices", fetch)
    assert client.get("/api/artifacts/private/benchmark?symbol=SPY").status_code == 404
    assert client.get("/api/artifacts/owned/benchmark?symbol=UNKNOWN").status_code == 409
    response = client.get("/api/artifacts/owned/benchmark?symbol=SPY")
    assert response.status_code == 200
    assert response.json()["series"]["values"] == [100, None, 110]
    assert response.json()["delivery_source"] == "backtest_snapshot"
    response = client.get("/api/artifacts/owned/benchmark?symbol=BND")
    assert response.status_code == 200
    assert response.json()["snapshot_id"] == "benchmark"
    assert response.json()["series"]["values"] == [100, 98, 104]


@pytest.mark.parametrize("invalid_claim", [None, "nonce", "iss", "azp", "exp", "aud"])
def test_oidc_verifies_signed_claims_and_creates_revocable_server_session(client, monkeypatch, invalid_claim):
    import base64
    import json
    from urllib.parse import parse_qs, urlsplit
    import jwt
    from cryptography.hazmat.primitives.asymmetric import rsa
    from riskdesk import auth

    client.cookies.clear()
    response = client.get("/api/auth/login", follow_redirects=False)
    assert response.status_code == 307
    query = parse_qs(urlsplit(response.headers["location"]).query)
    flow = jwt.decode(
        client.cookies.get("riskdesk_oidc"),
        settings.session_secret,
        algorithms=["HS256"],
        audience="riskdesk-oidc",
    )
    challenge = (
        base64.urlsafe_b64encode(hashlib.sha256(flow["verifier"].encode()).digest()).rstrip(b"=").decode()
    )
    assert query["code_challenge"] == [challenge]
    assert query["code_challenge_method"] == ["S256"]
    private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(private.public_key()))
    public.update(kid="test-signing-key", use="sig")
    claims = {
        "sub": "oidc-test-user",
        "iss": auth._realm(True),
        "aud": settings.keycloak_client_id,
        "azp": settings.keycloak_client_id,
        "iat": time.time(),
        "exp": time.time() + 300,
        "nonce": flow["nonce"],
        "email": "oidc@example.test",
        "name": "OIDC test",
    }
    if invalid_claim:
        claims[invalid_claim] = time.time() - 300 if invalid_claim == "exp" else "wrong-value"
    signed = jwt.encode(claims, private, algorithm="RS256", headers={"kid": "test-signing-key"})

    class Response:
        def __init__(self, data):
            self.data = data

        def raise_for_status(self):
            pass

        def json(self):
            return self.data

    class IdentityProvider:
        def __init__(self, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            pass

        async def post(self, url, data):
            assert data["code_verifier"] == flow["verifier"]
            assert data["code"] == "test-authorization-code"
            return Response({"id_token": signed})

        async def get(self, url):
            return Response({"keys": [public]})

    monkeypatch.setattr(auth.httpx, "AsyncClient", IdentityProvider)
    response = client.get(
        "/api/auth/callback",
        params={"code": "test-authorization-code", "state": flow["state"]},
        follow_redirects=False,
    )
    if invalid_claim:
        assert response.status_code == 401
        assert client.get("/api/me").status_code == 401
        return
    assert response.status_code == 307
    assert "HttpOnly" in response.headers["set-cookie"]
    user = client.get("/api/me").json()
    assert user["id"] == claims["sub"] and user["is_demo"] is False
    raw = client.cookies.get("riskdesk_session")
    with store.transaction() as s:
        assert s.get(store.LoginSession, raw) is None
        assert s.get(store.LoginSession, hashlib.sha256(raw.encode()).hexdigest()) is not None
    client.headers["X-CSRF-Token"] = user["csrf_token"]
    assert client.post("/api/auth/logout").status_code == 200
    client.cookies.set("riskdesk_session", raw)
    assert client.get("/api/me").status_code == 401


def test_profile_unknown_choices_and_separate_layout(client):
    original = client.get("/api/profile").json()
    response = client.patch(
        "/api/profile", json={"expected_version": original["version"], "answers": {"crypto_inclusion": False}}
    )
    assert response.status_code == 200
    assert response.json()["summary"]["max_crypto_weight"] == 0
    stale = client.patch(
        "/api/profile", json={"expected_version": original["version"], "answers": {"goal": "income"}}
    )
    assert stale.status_code == 409
    assert (
        client.put(
            "/api/layout", json={"widget_order": ["risk", "scenario", "allocation", "performance"]}
        ).status_code
        == 200
    )
    assert client.get("/api/profile").json() == response.json()
    assert (
        client.patch(
            "/api/profile",
            json={"expected_version": response.json()["version"], "answers": {"goal": "anything"}},
        ).status_code
        == 409
    )


def test_uploads_are_real_images_and_are_owner_scoped(client):
    bad = client.post(
        "/api/uploads", files={"file": ("bad.svg", b'<svg onload="alert(1)"></svg>', "image/svg+xml")}
    )
    assert bad.status_code == 422
    image = io.BytesIO()
    Image.new("RGB", (2, 2), "white").save(image, "PNG")
    result = client.post("/api/uploads", files={"file": ("sample.png", image.getvalue(), "image/png")})
    assert result.status_code == 200
    assert client.get(result.json()["url"]).headers["content-type"] == "image/jpeg"
    store.ensure_account("second-user", "second@example.test", "Second")
    with store.transaction() as s:
        s.add(
            store.LoginSession(
                id=hashlib.sha256(b"second-session").hexdigest(),
                user_id="second-user",
                csrf="second-csrf",
                expires=time.time() + 300,
            )
        )
    client.cookies.set("riskdesk_session", "second-session")
    assert client.get(result.json()["url"]).status_code == 404


def test_stream_returns_persisted_failure_without_fake_response(client):
    result = client.post("/api/runs", json={"question": "Review my portfolio"}).json()
    claim = store.claim_run("test-worker")
    store.fail_run(claim["id"], claim["lease_token"], "OpenAI API key is not configured.")
    events = client.get("/api/runs/" + result["run_id"] + "/events")
    assert events.status_code == 200
    assert "event: run_failed" in events.text and "OpenAI API key" in events.text
    assert "text_delta" not in events.text
    assert (
        client.post("/api/transcribe", files={"file": ("audio.webm", b"abc", "audio/webm")}).status_code
        == 503
    )


def test_persisted_image_reference_carries_owned_pixels_without_duplicate_attachments(client):
    image = io.BytesIO()
    Image.new("RGB", (8, 8), "teal").save(image, "PNG")
    upload = client.post(
        "/api/uploads", files={"file": ("chart.png", image.getvalue(), "image/png")}
    ).json()
    response = client.post("/api/runs", json={
        "question": "Read this previously uploaded chart.", "intent": "explain",
        "context_refs": [{"kind": "image", "id": upload["id"]}],
        "attachment_ids": [upload["id"]],
    })
    assert response.status_code == 202
    claimed = store.claim_run("image-context-test")
    assert [item["id"] for item in claimed["attachments"]] == [upload["id"]]
    assert claimed["attachments"][0]["mime_type"] == "image/jpeg"
    assert claimed["context_refs"][0]["content"]["image_id"] == upload["id"]
    assert client.get("/api/dashboard").json()["messages"][-1]["attachment_ids"] == [upload["id"]]


def test_image_context_enforces_ownership_and_combined_four_image_limit(client):
    image = io.BytesIO()
    Image.new("RGB", (8, 8), "teal").save(image, "PNG")
    ids = [client.post(
        "/api/uploads", files={"file": ("chart.png", image.getvalue(), "image/png")}
    ).json()["id"] for _ in range(5)]
    with store.transaction() as session:
        session.add(store.Upload(id="foreign-chart", user_id="another-user", path="private.jpg",
                                 filename="private.jpg", mime="image/jpeg"))
    foreign = client.post("/api/runs", json={
        "question": "Read chart.", "context_refs": [{"kind": "image", "id": "foreign-chart"}],
    })
    assert foreign.status_code == 409
    combined = client.post("/api/runs", json={
        "question": "Read charts.", "attachment_ids": ids[:4],
        "context_refs": [{"kind": "image", "id": ids[4]}],
    })
    assert combined.status_code == 409
    assert "four" in combined.json()["detail"]
    with store.transaction() as session:
        assert session.query(store.Run).count() == 0


def test_remote_image_must_be_rendered_in_an_owned_message(client):
    url = "https://example.com/chart.png"
    with store.transaction() as session:
        store._message(session, settings.demo_user_id, "assistant", f"![Chart]({url})")
    message = client.get("/api/dashboard").json()["messages"][-1]
    for invalid_id, invalid_url in [(message["id"], "https://example.com/other.png"),
                                     ("foreign-message", url),
                                     (message["id"], "https://127.0.0.1/private.png")]:
        response = client.post("/api/runs", json={
            "question": "Read the image.",
            "context_refs": [{"kind": "image", "id": invalid_id, "text": invalid_url}],
        })
        assert response.status_code == 409
    response = client.post("/api/runs", json={
        "question": "Read the chart.", "intent": "explain",
        "context_refs": [{"kind": "image", "id": message["id"], "text": url}] * 2,
    })
    assert response.status_code == 202
    claimed = store.claim_run("remote-image-test")
    assert claimed["attachments"] == [{"remote_url": url}]
    assert claimed["context_refs"][0]["content"]["image_url"] == url


def test_allocation_comparison_excludes_cash_and_keeps_account_weights(client):
    with store.transaction() as session:
        account = store.account(session, settings.demo_user_id, True)
        account.cash = 100
        account.positions = [
            {"symbol": "AAPL", "quantity": 1, "value": 40, "weight": 0.2,
             "asset_class": "stock", "data_as_of": "2026-12-01"},
            {"symbol": "MSFT", "quantity": 1, "value": 60, "weight": 0.3,
             "asset_class": "stock", "data_as_of": "2026-12-01"},
        ]
        account.target = {**account.target, "weights": {"AAPL": 0.4, "MSFT": 0.6}}
    data = client.get("/api/dashboard").json()
    artifact = next(a for a in data["artifacts"] if a["widget_id"] == "allocation")
    assert artifact["data"]["rows"] == [
        {"symbol": "AAPL", "actual": 0.4, "target": 0.4},
        {"symbol": "MSFT", "actual": 0.6, "target": 0.6},
    ]
    assert [h["weight"] for h in data["holdings"]] == [0.2, 0.3]
    assert not any(n["kind"] == "allocation_drift" for n in data["notices"])
    assert artifact["method"]["version"] == "2"
    with store.transaction() as session:
        account = store.account(session, settings.demo_user_id, True)
        account.positions = [{**p, "value": 0} for p in account.positions]
    data = client.get("/api/dashboard").json()
    artifact = next(a for a in data["artifacts"] if a["widget_id"] == "allocation")
    assert artifact["status"] == "partial"
    assert all(row["actual"] is None for row in artifact["data"]["rows"])
    assert not any(n["kind"] == "allocation_drift" for n in data["notices"])


def test_forged_context_and_foreign_origin_rejected(client):
    result = client.post(
        "/api/runs",
        json={
            "question": "Explain this",
            "context_refs": [{"kind": "artifact", "id": "another-user-artifact"}],
        },
    )
    assert result.status_code == 409
    result = client.post(
        "/api/runs",
        json={
            "question": "Explain this",
            "context_refs": [{"kind": "selection", "id": "unknown", "text": "fake quote"}],
        },
    )
    assert result.status_code == 409
    assert client.post("/api/demo/reset", headers={"Origin": "https://evil.example"}).status_code == 403


def test_selected_target_passes_http_schema_and_keeps_its_exact_weights(client):
    target = client.get("/api/dashboard").json()["target"]
    ref = {"kind": "allocation", "id": target["id"], "revision": target["version"]}
    response = client.post(
        "/api/runs", json={"question": "Explain this target", "context_refs": [ref], "intent": "explain"}
    )
    assert response.status_code == 202
    claimed = store.claim_run("test-worker")
    assert claimed["context_refs"][0]["content"] == target


def test_rendered_selection_keeps_authoritative_surrounding_message(client):
    content = "**Concentration** is _high_. The return was **-2.50%**."
    with store.transaction() as session:
        store._message(session, settings.demo_user_id, "assistant", content)
    message = client.get("/api/dashboard").json()["messages"][-1]
    response = client.post(
        "/api/runs",
        json={
            "question": "Explain this",
            "intent": "explain",
            "context_refs": [{"kind": "selection", "id": message["id"], "text": "Concentration is high."}],
        },
    )
    assert response.status_code == 202
    run = store.claim_run("worker")
    selected = run["context_refs"][0]["content"]
    assert selected["selected_text"] == "Concentration is high."
    assert selected["message"] == content


def test_crypto_opt_in_requires_at_least_one_permitted_asset(client):
    profile = client.get("/api/profile").json()
    response = client.patch(
        "/api/profile",
        json={
            "expected_version": profile["version"],
            "answers": {"crypto_inclusion": True, "crypto_assets": []},
        },
    )
    assert response.status_code == 200
    assert response.json()["complete"] is False
    assert "crypto_assets" in response.json()["unresolved"]


def test_unpriced_holdings_do_not_claim_complete_allocation_data(client):
    assert (
        client.put(
            "/api/holdings", json={"positions": [{"symbol": "AAPL", "quantity": 2}], "cash": 100}
        ).status_code
        == 200
    )
    dashboard = client.get("/api/dashboard").json()
    assert dashboard["coverage"]["status"] == "partial"
    allocation = next(a for a in dashboard["artifacts"] if a["widget_id"] == "allocation")
    assert allocation["status"] == "partial"
    assert allocation["data"]["rows"][0]["actual"] is None


def test_allocation_does_not_invent_a_target_for_a_new_account(client):
    store.ensure_account("without-target", "without-target@example.test", "Without target")
    with store.transaction() as s:
        s.get(store.LoginSession, hashlib.sha256(b"test-session").hexdigest()).user_id = "without-target"
    client.put("/api/holdings", json={"positions": [{"symbol": "AAPL", "quantity": 2}], "cash": 100})
    allocation = next(
        a for a in client.get("/api/dashboard").json()["artifacts"] if a["widget_id"] == "allocation"
    )
    assert all("target" not in row for row in allocation["data"]["rows"])


def test_demo_cannot_store_real_okx_credentials(client):
    response = client.post(
        "/api/connections/okx",
        json={"api_key": "test-key", "secret_key": "test-secret", "passphrase": "test", "region": "global"},
    )
    assert response.status_code == 403


def test_okx_read_only_import_preserves_stock_and_does_not_convert_usdt(client, monkeypatch):
    from riskdesk import connections

    store.ensure_account("real-test-user", "investor@example.test", "Investor")
    with store.transaction() as s:
        row = s.get(store.LoginSession, hashlib.sha256(b"test-session").hexdigest())
        row.user_id = "real-test-user"
    store.set_holdings("real-test-user", [{"symbol": "AAPL", "quantity": 2}], 100)
    credentials = {
        "api_key": "test-key",
        "secret_key": "not-a-real-secret",
        "passphrase": "test",
        "region": "global",
    }
    assert client.post("/api/connections/okx", json=credentials).status_code == 200
    with store.transaction() as s:
        row = s.get(store.Connection, "okx-real-test-user")
        assert "not-a-real-secret" not in row.encrypted
    called = []

    async def source(client, credentials, path, params=None):
        called.append(path)
        return {
            "/api/v5/account/config": [{"perm": "read_only"}],
            "/api/v5/account/balance": [
                {
                    "details": [
                        {"ccy": "BTC", "cashBal": "0.1", "liab": "0"},
                        {"ccy": "USDT", "cashBal": "1000"},
                    ]
                }
            ],
            "/api/v5/asset/balances": [{"ccy": "BTC", "bal": "0.02"}],
            "/api/v5/account/positions": [],
            "/api/v5/trade/fills-history": [],
            "/api/v5/account/bills-archive": [],
        }[path]

    monkeypatch.setattr(connections, "okx_get", source)
    result = client.post("/api/connections/okx/sync")
    assert result.status_code == 200
    assert result.json()["unsupported_assets"] == ["USDT"]
    portfolio = store.get_user_portfolio("real-test-user")
    assert portfolio["cash"] == 100
    assert {p["symbol"]: p["quantity"] for p in portfolio["holdings"]} == {
        "AAPL": 2,
        "BTC-USD": pytest.approx(0.12),
    }
    store.create_run("real-test-user", {"question": "Review my portfolio"})
    worker = store.claim_run("worker")
    store.complete_run(
        worker["id"],
        worker["lease_token"],
        {
            "valuation": {
                "source": "Yahoo Finance",
                "data_as_of": "2026-12-02",
                "prices": {"AAPL": 200, "BTC-USD": 90000},
            },
        },
    )
    reviewed = {p["symbol"]: p for p in store.get_user_portfolio("real-test-user")["holdings"]}
    assert reviewed["BTC-USD"]["source"] == "OKX"
    assert reviewed["AAPL"]["source"] == "Manual"
    assert reviewed["BTC-USD"]["valuation_source"] == "Yahoo Finance"
    assert reviewed["BTC-USD"]["value"] == pytest.approx(10800)
    assert reviewed["BTC-USD"]["data_as_of"] == "2026-12-02"
    assert client.post("/api/connections/okx/sync").status_code == 200
    refreshed = store.get_user_portfolio("real-test-user")
    assert refreshed["cash"] == 100
    assert {p["symbol"]: p["quantity"] for p in refreshed["holdings"]} == {
        "AAPL": 2,
        "BTC-USD": pytest.approx(0.12),
    }
    assert len(refreshed["holdings"]) == 2
    assert all("/trade/order" not in p for p in called)


def test_okx_signs_only_allowlisted_get_endpoint(monkeypatch):
    import asyncio
    from riskdesk.connections import okx_get

    recorded = {}

    class Response:
        def raise_for_status(self):
            return None

        def json(self):
            return {"code": "0", "data": []}

    class Client:
        async def get(self, url, headers):
            recorded.update(url=url, headers=headers)
            return Response()

    creds = {"api_key": "key", "secret_key": "secret", "passphrase": "phrase", "region": "us"}
    asyncio.run(okx_get(Client(), creds, "/api/v5/account/balance"))
    assert recorded["url"] == "https://us.okx.com/api/v5/account/balance"
    assert recorded["headers"]["OK-ACCESS-SIGN"]
    assert "secret" not in recorded["headers"].values()


def test_dictation_blank_base_url_uses_provider_default_and_returns_transcript(client, monkeypatch):
    from types import SimpleNamespace
    from riskdesk import api
    from riskdesk.config import DEFAULT_OPENAI_BASE_URL, Settings

    observed = {}

    class Provider:
        def __init__(self, **kwargs):
            observed.update(kwargs)
            self.audio = SimpleNamespace(transcriptions=self)

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            pass

        async def create(self, **kwargs):
            observed["request"] = kwargs
            return SimpleNamespace(text="Review my holdings.")

    monkeypatch.setattr(settings, "openai_api_key", "test-provider-key")
    monkeypatch.setenv("OPENAI_BASE_URL", "")
    monkeypatch.setattr(settings, "openai_base_url", Settings().openai_base_url)
    monkeypatch.setattr(api, "AsyncOpenAI", Provider)
    response = client.post("/api/transcribe", files={"file": ("recording.webm", b"test-audio", "audio/webm")})
    assert response.status_code == 200
    assert response.json() == {"text": "Review my holdings."}
    assert observed["base_url"] == DEFAULT_OPENAI_BASE_URL
    assert observed["request"]["language"] == "en"


@pytest.mark.parametrize("changed", ["holdings", "credentials"])
def test_okx_import_does_not_overwrite_changes_during_network_request(client, monkeypatch, changed):
    from riskdesk import connections

    uid = "concurrent-import-user"
    store.ensure_account(uid, "concurrent@example.test", "Concurrent")
    with store.transaction() as s:
        s.get(store.LoginSession, hashlib.sha256(b"test-session").hexdigest()).user_id = uid
    store.set_holdings(uid, [{"symbol": "AAPL", "quantity": 2}], 100)
    credentials = {
        "api_key": "test-key",
        "secret_key": "test-secret",
        "passphrase": "test",
        "region": "global",
    }
    assert client.post("/api/connections/okx", json=credentials).status_code == 200

    async def source(http_client, credentials, path, params=None):
        if path == "/api/v5/account/config":
            if changed == "holdings":
                store.set_holdings(uid, [{"symbol": "MSFT", "quantity": 3}], 500)
            else:
                with store.transaction() as s:
                    s.get(store.Connection, "okx-" + uid).encrypted = "rotated-credentials"
            return [{"perm": "read_only"}]
        return []

    monkeypatch.setattr(connections, "okx_get", source)
    response = client.post("/api/connections/okx/sync")
    assert response.status_code == 409
    portfolio = store.get_user_portfolio(uid)
    assert portfolio["cash"] == (500 if changed == "holdings" else 100)
    assert portfolio["holdings"][0]["symbol"] == ("MSFT" if changed == "holdings" else "AAPL")

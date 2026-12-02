"""Executed by check_postgres.py inside an isolated database, not against user data."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import hashlib
import json
import os
import re
import socket
import subprocess
import sys
import tempfile
from threading import Event
import time
from unittest.mock import patch

from fastapi.testclient import TestClient
import httpx
from sqlalchemy import select
from sqlalchemy.engine import make_url

from riskdesk import store
from riskdesk.api import app
from riskdesk.config import settings

database = os.environ.get("RISKDESK_AUDIT_DATABASE", "")
if not re.fullmatch(r"riskdesk_audit_[a-f0-9]{32}", database):
    raise SystemExit("A disposable audit database is required")
settings.database_url = (
    make_url(settings.database_url).set(database=database).render_as_string(hide_password=False)
)
settings.openai_api_key = ""
settings.data_dir = tempfile.mkdtemp(prefix="riskdesk-audit-")
store.reset_engine()
store.migrate()
store.seed_demo()
uid = settings.demo_user_id
results = []


def check(name, function):
    try:
        function()
    except Exception as error:
        print(
            json.dumps(
                {
                    "status": "failed",
                    "failed_check": name,
                    "error_type": type(error).__name__,
                    "passed": results,
                }
            )
        )
        raise SystemExit(0) from None
    results.append(name)


@contextmanager
def expect_lost():
    try:
        yield
    except store.LeaseLost:
        return
    raise AssertionError("Obsolete worker retained write access")


def generation():
    with store.transaction() as session:
        return store.account(session, uid).generation


def concurrent_resets():
    before = generation()
    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = [pool.submit(store.seed_demo, True) for _ in range(20)]
        for future in futures:
            future.result(timeout=20)
    assert generation() == before + 20


def refresh_locked_identity():
    with store.transaction() as session:
        expected = store.account(session, uid).generation + 1
        store.seed_demo(True)
        assert store.account(session, uid, True).generation == expected


@contextmanager
def paused(function_name):
    entered, release = Event(), Event()
    original = getattr(store, function_name)

    def block(*args, **kwargs):
        entered.set()
        assert release.wait(10), "Audit coordination timed out"
        return original(*args, **kwargs)

    with patch.object(store, function_name, block):
        try:
            yield entered, release
        finally:
            release.set()


def create_after_reset():
    with paused("_retain_allocation") as (entered, release), ThreadPoolExecutor(max_workers=2) as pool:
        reset = pool.submit(store.seed_demo, True)
        assert entered.wait(5)
        created = pool.submit(store.create_run, uid, {"question": "Audit concurrent creation"})
        time.sleep(0.15)
        assert not created.done()
        release.set()
        reset.result(timeout=10)
        run = created.result(timeout=10)
    with store.transaction() as session:
        row = session.get(store.Run, run["run_id"])
        assert row.generation == store.account(session, uid).generation and row.status == "queued"
    store.cancel_run(uid, run["run_id"])


def reset_after_create():
    with paused("_message") as (entered, release), ThreadPoolExecutor(max_workers=2) as pool:
        created = pool.submit(store.create_run, uid, {"question": "Audit creation before reset"})
        assert entered.wait(5)
        reset = pool.submit(store.seed_demo, True)
        time.sleep(0.15)
        assert not reset.done()
        release.set()
        run = created.result(timeout=10)
        reset.result(timeout=10)
    assert store.get_run(uid, run["run_id"])["status"] == "cancelled"


def reset_fences_completion():
    store.create_run(uid, {"question": "Audit late completion"})
    lease = store.claim_run("audit")
    with paused("_retain_allocation") as (entered, release), ThreadPoolExecutor(max_workers=2) as pool:
        reset = pool.submit(store.seed_demo, True)
        assert entered.wait(5)
        completion = pool.submit(
            store.complete_run, lease["id"], lease["lease_token"], {"content": "obsolete"}
        )
        time.sleep(0.15)
        assert not completion.done()
        release.set()
        reset.result(timeout=10)
        with expect_lost():
            completion.result(timeout=10)
    with store.transaction() as session:
        assert not list(session.scalars(select(store.Message).where(store.Message.user_id == uid)))


def concurrent_claim_is_exclusive():
    store.create_run(uid, {"question": "Audit exclusive worker claim"})
    with ThreadPoolExecutor(max_workers=8) as pool:
        leases = list(pool.map(store.claim_run, [f"audit-{n}" for n in range(8)]))
    winners = [lease for lease in leases if lease]
    assert len(winners) == 1
    store.cancel_run(uid, winners[0]["id"])


def cancelled_lease_cannot_write():
    store.create_run(uid, {"question": "Audit cancellation"})
    lease = store.claim_run("audit")
    store.cancel_run(uid, lease["id"])
    before = store.get_events(uid, lease["id"])
    assert not store.heartbeat(lease["id"], lease["lease_token"])
    for operation in (
        lambda: store.append_event(lease["id"], "text_delta", {"text": "obsolete"}, lease["lease_token"]),
        lambda: store.checkpoint_run(lease["id"], lease["lease_token"], {"stage": "obsolete"}),
        lambda: store.complete_run(lease["id"], lease["lease_token"], {"content": "obsolete"}),
        lambda: store.fail_run(lease["id"], lease["lease_token"], "obsolete"),
    ):
        with expect_lost():
            operation()
    assert store.get_events(uid, lease["id"]) == before


def process_restart_recovers_checkpoint():
    store.create_run(uid, {"question": "Audit process restart"})
    lease = store.claim_run("terminated-worker")
    store.checkpoint_run(lease["id"], lease["lease_token"], {"research": {"finished": True}})
    with store.transaction() as session:
        session.get(store.Run, lease["id"]).lease_until = time.time() - 1
    # A separate Python process has no parent ORM/cache state and reclaims durable state.
    source = "from riskdesk import store\nimport json\nr=store.claim_run('replacement-worker')\nprint(json.dumps(r))"
    result = subprocess.run(
        [sys.executable, "-c", source],
        text=True,
        capture_output=True,
        timeout=20,
        env={**os.environ, "DATABASE_URL": settings.database_url, "OPENAI_API_KEY": ""},
    )
    assert result.returncode == 0
    replacement = json.loads(result.stdout)
    assert replacement["id"] == lease["id"]
    assert replacement["checkpoint"] == {"research": {"finished": True}}
    assert replacement["lease_token"] != lease["lease_token"]
    with expect_lost():
        store.complete_run(lease["id"], lease["lease_token"], {"content": "obsolete"})
    store.complete_run(replacement["id"], replacement["lease_token"], {"content": "Recovered audit"})
    assert store.get_run(uid, lease["id"])["status"] == "completed"


def sse_reconnect_and_ownership():
    store.create_run(uid, {"question": "Audit SSE reconnect"})
    lease = store.claim_run("audit")
    first = store.append_event(lease["id"], "text_delta", {"text": "first"}, lease["lease_token"])
    second = store.append_event(lease["id"], "text_delta", {"text": "second"}, lease["lease_token"])
    store.complete_run(lease["id"], lease["lease_token"], {"content": "firstsecond"})
    token = "isolated-audit-session"
    with store.transaction() as session:
        session.add(
            store.LoginSession(
                id=hashlib.sha256(token.encode()).hexdigest(),
                user_id=uid,
                csrf="isolated-csrf",
                expires=time.time() + 120,
            )
        )
    store.reset_engine()
    with TestClient(app) as client:
        client.cookies.set("riskdesk_session", token)
        path = f"/api/runs/{lease['id']}/events"
        response = client.get(path, headers={"Last-Event-ID": str(first)})
        assert response.status_code == 200
        ids = [int(line[4:]) for line in response.text.splitlines() if line.startswith("id: ")]
        assert ids == [e["id"] for e in store.get_events(uid, lease["id"], first)]
        assert first not in ids and second in ids and "event: run_completed" in response.text
        response = client.get(path + f"?after={second}", headers={"Last-Event-ID": str(first)})
        assert f"id: {second}\n" not in response.text
        assert client.get(path, headers={"Last-Event-ID": "bad"}).status_code == 400
        store.ensure_account("audit-other", "other@example.test", "Other")
        with store.transaction() as session:
            session.add(
                store.LoginSession(
                    id=hashlib.sha256(b"other-session").hexdigest(),
                    user_id="audit-other",
                    csrf="other",
                    expires=time.time() + 120,
                )
            )
        client.cookies.set("riskdesk_session", "other-session")
        assert client.get(path).status_code == 404
        client.cookies.set("riskdesk_session", token)
        with store.transaction() as session:
            session.get(store.LoginSession, hashlib.sha256(token.encode()).hexdigest()).expires = 0
        assert client.get(path).status_code == 401


def api_restart_preserves_session_and_sse_cursor():
    token = "restart-audit-session"
    with store.transaction() as session:
        session.add(
            store.LoginSession(
                id=hashlib.sha256(token.encode()).hexdigest(),
                user_id=uid,
                csrf="restart-audit",
                expires=time.time() + 120,
            )
        )
    store.create_run(uid, {"question": "Audit HTTP restart"})
    lease = store.claim_run("audit")
    first = store.append_event(lease["id"], "text_delta", {"text": "before restart"}, lease["lease_token"])
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    env = {
        **os.environ,
        "DATABASE_URL": settings.database_url,
        "OPENAI_API_KEY": "",
        "DATA_DIR": settings.data_dir,
    }
    command = [
        sys.executable,
        "-m",
        "uvicorn",
        "riskdesk.api:app",
        "--host",
        "127.0.0.1",
        "--port",
        str(port),
        "--no-access-log",
        "--log-level",
        "critical",
    ]
    base = f"http://127.0.0.1:{port}"

    @contextmanager
    def server():
        process = subprocess.Popen(command, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            for _ in range(80):
                try:
                    if httpx.get(base + "/healthz", timeout=0.5).status_code == 200:
                        break
                except httpx.HTTPError:
                    pass
                assert process.poll() is None, "Isolated API did not start"
                time.sleep(0.1)
            else:
                raise AssertionError("Isolated API readiness timed out")
            yield
        finally:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)

    path = f"/api/runs/{lease['id']}/events"
    with httpx.Client(base_url=base, cookies={"riskdesk_session": token}, timeout=10) as client:
        with server():
            with client.stream("GET", path) as response:
                assert response.status_code == 200
                for line in response.iter_lines():
                    if line == f"id: {first}":
                        break
                else:
                    raise AssertionError("Initial SSE event was not delivered")
        second = store.append_event(
            lease["id"], "text_delta", {"text": "after restart"}, lease["lease_token"]
        )
        store.complete_run(lease["id"], lease["lease_token"], {"content": "Recovered HTTP stream"})
        with server():
            assert client.get("/api/me").status_code == 200
            response = client.get(path, headers={"Last-Event-ID": str(first)})
            assert response.status_code == 200
            assert f"id: {first}\n" not in response.text and f"id: {second}\n" in response.text
            assert "event: run_completed" in response.text


for label, function in (
    ("20 concurrent resets preserve generations", concurrent_resets),
    ("locked identity refresh sees committed reset", refresh_locked_identity),
    ("creation waits for reset", create_after_reset),
    ("reset waits for creation and cancels old run", reset_after_create),
    ("reset fences late completion", reset_fences_completion),
    ("concurrent worker claims are exclusive", concurrent_claim_is_exclusive),
    ("cancel fences every worker write", cancelled_lease_cannot_write),
    ("fresh process reclaims checkpoint and fences old lease", process_restart_recovers_checkpoint),
    ("SSE cursor replay, ownership and expiry", sse_reconnect_and_ownership),
    (
        "actual API process restart preserves login and SSE cursor",
        api_restart_preserves_session_and_sse_cursor,
    ),
):
    check(label, function)
store.reset_engine()
print(json.dumps({"status": "passed", "checks": results, "model_calls": 0}))

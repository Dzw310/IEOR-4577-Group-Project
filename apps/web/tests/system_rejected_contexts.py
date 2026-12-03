"""Actual invalid-context rejection checks. No valid run or paid request."""

import json
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[3]
REPORT = ROOT / "reports/system-validation/frontend"
BASE = "http://localhost:8080"

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    qa = browser.new_context(storage_state=str(ROOT / ".local/qa/frontend-session.json"))
    demo = browser.new_context(storage_state=str(ROOT / ".local/qa/demo-session.json"))
    before = qa.request.get(BASE + "/api/dashboard").json()
    foreign = demo.request.get(BASE + "/api/dashboard").json()["target"]
    me = qa.request.get(BASE + "/api/me").json()
    assert not before.get("active_run_id") and before.get("target")
    selected = next(message for message in reversed(before["messages"]) if message["role"] == "assistant")
    cases = [
        (
            "stale_allocation_revision",
            {
                "kind": "allocation",
                "id": before["target"]["id"],
                "revision": before["target"]["version"] + 9997,
            },
        ),
        (
            "foreign_demo_allocation",
            {"kind": "allocation", "id": foreign["id"], "revision": foreign["version"]},
        ),
        (
            "forged_selected_value",
            {"kind": "selection", "id": selected["id"], "text": "AAPL 99.99% invented-value-qa"},
        ),
    ]
    checks = []
    for name, reference in cases:
        response = qa.request.post(
            BASE + "/api/runs",
            headers={"X-CSRF-Token": me["csrf_token"]},
            data={
                "question": "Explain only the selected content.",
                "intent": "explain",
                "context_refs": [reference],
            },
        )
        assert response.status == 409, (
            f"Invalid context unexpectedly returned HTTP {response.status}; stop without retry."
        )
        after = qa.request.get(BASE + "/api/dashboard").json()
        assert after.get("active_run_id") == before.get("active_run_id")
        assert after["messages"] == before["messages"]
        assert all(
            after[key] == before[key]
            for key in [
                "holdings_version",
                "profile_version",
                "portfolio_version",
                "target",
                "holdings",
                "cash",
            ]
        )
        checks.append(
            {
                "case": name,
                "status": response.status,
                "message_history_unchanged": True,
                "no_active_run": True,
            }
        )
    (REPORT / "rejected-context-observations.json").write_text(
        json.dumps({"cases": checks, "valid_runs_submitted": 0}, indent=2) + "\n"
    )
    path = REPORT / "matrix.json"
    matrix = json.loads(path.read_text())
    item = next(f for f in matrix["features"] if f["id"] == "stale_ref_and_recovery")
    note = "Actual API rejects stale target revision, real foreign demo allocation and forged selected numeric text with409 before queue/message creation. Actual risk request accepted valid target/artifact/visible table refs; real reconnect passed. Browser fixtures separately verify cursor=8, duplicate suppression and recovery text reset."
    item.update(status="pass", mode="actual + fixture", note=note)
    item.setdefault("attempts", []).append({"status": "pass", "note": note})
    path.write_text(json.dumps(matrix, indent=2) + "\n")
    print("Three actual invalid references rejected409; no queued run or history change.")
    browser.close()

"""Read-only running-stack checks; optional real MCP/cache check, never model calls."""

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from urllib.error import HTTPError
from urllib.request import urlopen
import uuid

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--env-file", default=".env.local")
    parser.add_argument("--origin", default="http://localhost:8080")
    parser.add_argument(
        "--mcp", action="store_true", help="Call actual market MCP twice, possibly fetching Yahoo"
    )
    args = parser.parse_args()
    compose = ["docker", "compose", "--env-file", args.env_file]

    def run(arguments, content=None):
        result = subprocess.run(
            compose + arguments, input=content, text=True, capture_output=True, timeout=120, cwd=ROOT
        )
        if result.returncode:
            raise RuntimeError("Runtime command failed; output withheld to protect secrets")
        return result.stdout

    rows = [json.loads(line) for line in run(["ps", "--format", "json"]).splitlines()]
    assert len(rows) == 10 and all(row["State"] == "running" for row in rows)
    assert all(row.get("Health") == "healthy" for row in rows if row["Service"] != "worker")
    for endpoint in ("/healthz", "/api/health"):
        with urlopen(args.origin + endpoint, timeout=10) as response:
            assert response.status == 200 and json.load(response) == {"status": "ok"}
    modules = ["config", "agent_models", "worker", "api", "store", "content", "notices", "quant", "providers"]
    expected = {
        name: hashlib.sha256((ROOT / "src/riskdesk" / f"{name}.py").read_bytes()).hexdigest()
        for name in modules
    }
    source_check = (
        "import hashlib,importlib,json\nfrom pathlib import Path\n"
        + "names="
        + repr(modules)
        + "\n"
        + "print(json.dumps({name:hashlib.sha256(Path(importlib.import_module('riskdesk.'+name).__file__).read_bytes()).hexdigest() for name in names}))\n"
    )
    services = ["api", "worker", "planner", "research", "quant", "mcp"]
    for service in services:
        installed = json.loads(run(["exec", "-T", service, "python", "-"], source_check))
        assert installed == expected, f"Installed source mismatch in {service}; rebuild before testing"
    canary = "audit-query-" + uuid.uuid4().hex
    try:
        urlopen(args.origin + "/api/auth/callback?code=" + canary + "&state=" + canary, timeout=10)
    except HTTPError as error:
        assert error.code == 401
    logs = run(["logs", "--no-color", "--tail", "3000"])
    assert canary not in logs, "Callback query parameters reached access logs"
    values = {}
    for line in (ROOT / args.env_file).read_text().splitlines():
        name, separator, value = line.partition("=")
        value = value.strip().strip('"').strip("'")
        if (
            separator
            and len(value) >= 8
            and any(word in name for word in ["PASSWORD", "SECRET", "TOKEN", "API_KEY"])
        ):
            values[name] = value
    matches = [name for name, value in values.items() if value in logs]
    report = {
        "running_services": len(rows),
        "health_checks": 9,
        "web_to_api_database_health": True,
        "log_lines_scanned": len(logs.splitlines()),
        "runtime_secret_names_found": matches,
        "callback_query_logged": False,
        "model_calls": 0,
        "installed_source": {"services": services, "modules": modules, "all_match": True},
    }
    if matches:
        print(json.dumps(report, indent=2))
        raise ValueError("Runtime secrets found in logs")
    if args.mcp:
        code = """
import asyncio,json
from datetime import datetime,timedelta,timezone
from riskdesk.agent_client import call_mcp
from riskdesk.config import settings
async def main():
    async def record(kind,body):
        pass
    end=datetime.now(timezone.utc).date()
    args={"symbols":["AAPL","SPY"],"start":(end-timedelta(days=180)).isoformat(),"end":end.isoformat(),"refresh":False}
    first=await call_mcp("market_get_prices",args,settings.demo_user_id,"runtime_audit",record)
    second=await call_mcp("market_get_prices",args,settings.demo_user_id,"runtime_audit",record)
    assert second["cache_hit"] is True and second["upstream_attempted"] is False
    assert first["snapshot_id"]==second["snapshot_id"] and first["data_as_of"]==second["data_as_of"]
    sealed=await call_mcp("market_read_snapshot",{"snapshot_id":first["snapshot_id"]},settings.demo_user_id,"runtime_audit",record)
    assert sealed["prices"]==first["prices"]
    print(json.dumps({"first_delivery":first["delivery_source"],"second_delivery":second["delivery_source"],"second_cache_hit":True,"second_upstream_attempted":False,"sealed_snapshot_matches":True,"data_as_of":first["data_as_of"]}))
asyncio.run(main())
"""
        report["mcp"] = json.loads(run(["exec", "-T", "worker", "python", "-"], code))
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(
            f"Runtime audit failed: {type(error).__name__}; no raw logs or credentials printed",
            file=sys.stderr,
        )
        raise SystemExit(1) from None

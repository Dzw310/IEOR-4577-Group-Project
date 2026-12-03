"""Opt-in local restart regression: move API to a new IP while nginx keeps running.

Run only during an idle local QA window. This briefly disconnects/recreates API,
preserves its model configuration, and never invokes a model or changes user data.
"""

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.request import urlopen
import uuid

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--recreate-api", action="store_true", help="Required explicit restart opt-in")
    parser.add_argument("--env-file", default=".env.local")
    parser.add_argument("--origin", default="http://localhost:8080")
    args = parser.parse_args()
    if not args.recreate_api:
        parser.error("--recreate-api is required; use only in an idle local QA window")
    compose = ["docker", "compose", "--env-file", args.env_file]
    environment = os.environ.copy()

    def run(command, content=None):
        result = subprocess.run(
            command,
            input=content,
            capture_output=True,
            text=True,
            timeout=120,
            cwd=ROOT,
            env=environment,
        )
        if result.returncode:
            raise RuntimeError("Container command failed; raw output withheld")
        return result.stdout.strip()

    def request(path):
        with urlopen(args.origin + path, timeout=5) as response:
            return json.load(response)

    check_idle = """
import json
from sqlalchemy import select,func
from riskdesk import store
from riskdesk.config import settings
with store.transaction() as s:
    active=s.scalar(select(func.count()).select_from(store.Run).where(store.Run.status.in_(['queued','running'])))
assert active==0, 'Wait for active analysis runs to finish'
print(json.dumps({'OPENAI_API_KEY':settings.openai_api_key,'OPENAI_BASE_URL':settings.openai_base_url,'OPENAI_MODEL':settings.openai_model}))
"""
    # These values stay in this process memory; never log or persist them.
    environment.update(json.loads(run(compose + ["exec", "-T", "api", "python", "-"], check_idle)))
    api = run(compose + ["ps", "-q", "api"])
    web = run(compose + ["ps", "-q", "web"])
    started = run(["docker", "inspect", "--format", "{{.State.StartedAt}}", web])
    networks = json.loads(run(["docker", "inspect", "--format", "{{json .NetworkSettings.Networks}}", api]))
    assert len(networks) == 1, "This local regression requires one Compose network"
    network, details = next(iter(networks.items()))
    old_ip = details["IPAddress"]
    holder = "riskdesk-dns-audit-" + uuid.uuid4().hex[:8]
    canary = "audit-query-" + uuid.uuid4().hex
    try:
        run(["docker", "network", "disconnect", network, api])
        run(
            [
                "docker",
                "run",
                "-d",
                "--rm",
                "--name",
                holder,
                "--network",
                network,
                "--ip",
                old_ip,
                "--entrypoint",
                "/bin/sh",
                "riskdesk-web:dev",
                "-c",
                "sleep 180",
            ]
        )
        time.sleep(6)
        for path in ("/healthz", "/api/auth/callback?code=" + canary + "&state=" + canary):
            try:
                request(path)
                raise AssertionError("Proxy falsely passed while API was disconnected")
            except HTTPError as error:
                assert error.code in (502, 504)
        run(compose + ["up", "-d", "--no-build", "--no-deps", "--force-recreate", "api"])
        recovered = False
        for _ in range(40):
            try:
                if request("/api/health") == {"status": "ok"}:
                    recovered = True
                    break
            except (HTTPError, URLError, TimeoutError):
                pass
            time.sleep(1)
        assert recovered, "Proxy did not recover after API recreation"
        current_api = run(compose + ["ps", "-q", "api"])
        current_networks = json.loads(
            run(["docker", "inspect", "--format", "{{json .NetworkSettings.Networks}}", current_api])
        )
        assert current_networks[network]["IPAddress"] != old_ip
        assert web == run(compose + ["ps", "-q", "web"])
        assert started == run(["docker", "inspect", "--format", "{{.State.StartedAt}}", web])
        assert request("/healthz") == {"status": "ok"}
        assert "issuer" in request("/auth/realms/riskdesk/.well-known/openid-configuration")
        assert canary not in run(compose + ["logs", "--no-color", "--tail", "100", "web"])
        print(
            json.dumps(
                {
                    "api_address_changed": True,
                    "web_not_restarted": True,
                    "proxy_recovered": True,
                    "web_api_database_health": True,
                    "failed_callback_query_logged": False,
                    "model_calls": 0,
                },
                indent=2,
            )
        )
    finally:
        subprocess.run(["docker", "rm", "-f", holder], capture_output=True, timeout=30)
        # Restore connectivity if a failure happened before API was replaced.
        current_api = run(compose + ["ps", "-q", "api"])
        if not current_api:
            run(compose + ["up", "-d", "--no-build", "--no-deps", "api"])
            current_api = run(compose + ["ps", "-q", "api"])
        if current_api == api:
            current_networks = json.loads(
                run(["docker", "inspect", "--format", "{{json .NetworkSettings.Networks}}", api])
            )
            if network not in current_networks:
                run(["docker", "network", "connect", "--alias", "api", network, api])


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(f"Proxy regression failed: {type(error).__name__}; raw output withheld", file=sys.stderr)
        raise SystemExit(1) from None

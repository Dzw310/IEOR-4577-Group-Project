"""Run isolated PostgreSQL integration scenarios using the running Compose images.

Creates and removes only a uniquely named disposable database. Never calls a model.
"""

import argparse
import json
from pathlib import Path
import subprocess
import sys
import uuid

ROOT = Path(__file__).resolve().parents[1]


def run(arguments, *, content=None, timeout=120):
    result = subprocess.run(
        arguments,
        input=content,
        text=True,
        capture_output=True,
        timeout=timeout,
        cwd=ROOT,
    )
    if result.returncode:
        # Runtime errors can contain connection URLs; do not print captured stderr.
        raise RuntimeError(
            f"Integration subprocess failed (exit {result.returncode}); no credentials printed"
        )
    return result.stdout


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--env-file", default=".env.local")
    args = parser.parse_args()
    compose = ["docker", "compose", "--env-file", args.env_file, "exec", "-T"]
    database = "riskdesk_audit_" + uuid.uuid4().hex
    created = False
    try:
        run(
            compose
            + [
                "postgres",
                "psql",
                "-U",
                "postgres",
                "-v",
                "ON_ERROR_STOP=1",
                "-c",
                f"CREATE DATABASE {database} OWNER riskdesk",
            ]
        )
        created = True
        source = (ROOT / "infra/tests/postgres_scenarios.py").read_text()
        output = run(
            compose
            + ["-e", "RISKDESK_AUDIT_DATABASE=" + database, "-e", "OPENAI_API_KEY=", "api", "python", "-"],
            content=source,
        )
        report = json.loads(output)
        assert report["status"] == "passed", report.get("failed_check", "scenario failed")
        print(json.dumps(report, indent=2))
    finally:
        if created:
            run(
                compose
                + [
                    "postgres",
                    "psql",
                    "-U",
                    "postgres",
                    "-v",
                    "ON_ERROR_STOP=1",
                    "-c",
                    f"DROP DATABASE {database} WITH (FORCE)",
                ]
            )
            print("Disposable audit database removed; application databases unchanged.")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(f"PostgreSQL audit failed: {type(error).__name__}. No secret output emitted.", file=sys.stderr)
        raise SystemExit(1) from None

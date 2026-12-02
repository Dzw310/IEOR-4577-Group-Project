"""Start the two local agents and the browser dashboard."""
import os
from pathlib import Path
import subprocess
import sys
import time

import httpx

root = Path(__file__).resolve().parent


def main():
    os.chdir(root)
    if Path(".env").exists():
        for line in Path(".env").read_text().splitlines():
            key, separator, value = line.partition("=")
            if separator and key.strip() in {"OPENAI_API_KEY", "OPENAI_MODEL", "TAVILY_API_KEY"}:
                os.environ.setdefault(key.strip(), value.strip())
    processes = []
    try:
        for app, port in (("risk", 8761), ("news", 8762)):
            processes.append(subprocess.Popen([sys.executable, "-m", "uvicorn", f"analysts:{app}_app",
                                              "--host", "127.0.0.1", "--port", str(port)]))
        with httpx.Client(timeout=1, trust_env=False) as client:
            for process, port in zip(processes, (8761, 8762)):
                for attempt in range(40):
                    if process.poll() is not None:
                        raise RuntimeError(f"Analyst on port {port} exited during startup.")
                    try:
                        client.get(f"http://127.0.0.1:{port}/.well-known/agent-card.json").raise_for_status()
                        break
                    except httpx.HTTPError:
                        time.sleep(0.25)
                else:
                    raise RuntimeError(f"Analyst on port {port} was not ready.")
        processes.append(subprocess.Popen([sys.executable, "-m", "streamlit", "run", "app.py",
                                          "--server.address", "127.0.0.1", "--server.port", "8505",
                                          "--browser.gatherUsageStats", "false"]))
        return processes[-1].wait()
    except KeyboardInterrupt:
        return 0
    finally:
        for process in reversed(processes):
            if process.poll() is None:
                process.terminate()
        for process in processes:
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


if __name__ == "__main__":
    sys.exit(main())

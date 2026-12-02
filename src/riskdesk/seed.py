"""Explicit schema and demo jobs; never reset accounts on API startup."""

import argparse
import asyncio
from riskdesk import store


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["migrate", "demo", "reset-demo"])
    command = parser.parse_args().command
    if command == "migrate":
        store.migrate()
        from riskdesk.providers import initialize_provider_tables
        from riskdesk.agents import initialize_agent_tables

        initialize_provider_tables()
        asyncio.run(initialize_agent_tables())
    else:
        store.seed_demo(reset=command == "reset-demo")
    print(f"{command}: complete")


if __name__ == "__main__":
    main()

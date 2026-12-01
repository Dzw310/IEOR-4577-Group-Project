#!/bin/bash
set -e
cd "$(dirname "$0")"
if ! command -v docker >/dev/null 2>&1; then echo 'Install and open Docker Desktop first.'; read -r -p 'Press Enter to close.'; exit 1; fi
if [[ ! -f .env ]]; then cp .env.example .env; fi
docker compose up -d --build
echo 'Langflow: http://localhost:7860 | Dashboard: http://localhost:8501'
echo 'Import flows and configure keys/A2A URLs using README_FIRST.md. First startup may take several minutes.'
read -r -p 'Press Enter to close.'

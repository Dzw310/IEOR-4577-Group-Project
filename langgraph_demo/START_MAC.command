#!/bin/bash
set -e
cd "$(dirname "$0")"
if [[ ! -x .venv/bin/python ]]; then
  if [[ -x /opt/anaconda3/envs/eventlens/bin/python ]]; then
    /opt/anaconda3/envs/eventlens/bin/python -m venv .venv
  else
    python3.11 -m venv .venv
  fi
fi
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python launch.py

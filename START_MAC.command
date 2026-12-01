#!/bin/bash
set -e
cd "$(dirname "$0")"
if [[ -x "$PWD/.venv/bin/python" ]]; then
 PY="$PWD/.venv/bin/python"
elif [[ -x /opt/anaconda3/envs/eventlens/bin/python ]]; then
 PY=/opt/anaconda3/envs/eventlens/bin/python
elif command -v python3.11 >/dev/null 2>&1; then
 if [[ ! -d .team-venv ]]; then python3.11 -m venv .team-venv; fi
 PY="$PWD/.team-venv/bin/python"
else
 echo 'Install Python 3.11 or create a Conda environment: conda create -n eventlens python=3.11 pip -y'
 read -r -p 'Press Enter to close.'
 exit 1
fi
"$PY" -m pip install -r frontend/requirements.txt || { read -r -p 'Install failed. Press Enter to close.'; exit 1; }
echo 'Open http://localhost:8504. Keep this window open.'
"$PY" -m streamlit run frontend/app.py --server.address=127.0.0.1 --server.port=8504 --browser.gatherUsageStats=false

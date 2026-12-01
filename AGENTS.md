# Repository Guidelines

## Project Structure & Module Organization

- `frontend/app.py`: Streamlit dashboard, portfolio calculations, charts, and Langflow API calls; dependencies live in `frontend/requirements.txt`.
- `custom_components/a4/`: Langflow Price Analytics and News Headlines tools. Preserve the empty `__init__.py` required for component discovery.
- `flows/`: exported Risk Desk coordinator and specialist workflows.
- `workspace/a4/a4_prices.csv`: historical prices; the dashboard saves `portfolio.json` alongside it.
- `eval/results/*.jsonl`, `screenshots/`, and `A4_walkthrough_log.md`: historical evaluation evidence.
- `OPEN_DEMO.html`: standalone offline preview. See `README_FIRST.md` for setup and workflow imports.

## Build, Test, and Development Commands

Run commands from the project root. Use Python 3.11 for local development:

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r frontend/requirements.txt
python -m streamlit run frontend/app.py --server.port=8504 --server.address=127.0.0.1
```

These commands create the environment, install pinned dependencies, and launch the dashboard.

- Copy `.env.example` to `.env` if absent, then configure credentials and the imported coordinator flow ID as described in the README.
- `docker compose up -d --build`: build/start Langflow on port 7860 and the dashboard on 8501.
- `docker compose restart langflow`: reload custom component edits.
- `docker compose down`: stop the services.

## Coding Style & Naming Conventions

Use four-space indentation, double-quoted strings, `snake_case` functions/files, `PascalCase` component classes, and `UPPER_SNAKE_CASE` constants. Follow existing type hints and docstrings. No formatter or linter is configured.

Keep Langflow module-level imports unconditional; import heavy or optional dependencies inside consuming methods. Keep tool method names and `Output(info=...)` descriptions synchronized. Preserve matching financial definitions between dashboard and Price Analytics calculations.

## Testing Guidelines

No automated test suite, CI configuration, or coverage threshold is included. The README records prior Streamlit AppTest validation. For new automated tests, use `tests/test_*.py` and document the runner.

Manually check dashboard windows, weights, charts, and portfolio saving. For workflow changes, test each specialist before the coordinator; compare metrics using identical dates and weights. Record commands and results. Saved evaluation JSONL files are evidence; the walkthrough's `run_eval.py` is not included.

## Commit & Pull Request Guidelines

Use concise imperative commit subjects, such as `Fix portfolio date alignment`. PRs should explain changes, link relevant issues, report validation and limitations, and include screenshots for UI changes.

## Security & Configuration

Keep credentials in ignored `.env` or session inputs. Never commit keys, credential-bearing flow exports, or local Langflow databases. Preserve pinned dependencies and localhost port bindings.

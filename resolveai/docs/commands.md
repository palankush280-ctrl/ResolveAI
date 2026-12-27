# Command reference

Run Python commands from the project root with the virtual environment active.

## Setup
| Command | What it does |
|---|---|
| `python -m venv .venv` | create a private environment |
| `.venv\Scripts\activate` (Windows) / `source .venv/bin/activate` | turn it on |
| `pip install -r requirements.txt` | install the backend |
| `copy .env.example .env` (Windows) / `cp .env.example .env` | create your settings file, then add your key and a STAFF_PASSWORD |
| `python -m src.rag.ingest` | build the policy search index (rerun after editing a policy) |
| `python -m src.db --reset` | rebuild the fake shop data (deletes accounts and tickets too). Staff accounts are recreated on the next start |

## Run it
| Command | What it does |
|---|---|
| `uvicorn src.api:app --reload` | backend. Customer portal at http://127.0.0.1:8000/ and staff console at http://127.0.0.1:8000/console/ (needs the web pages built first, see below), API docs at /docs |
| `cd frontend; npm install; npm run build` | build the two web pages once (needs Node 18 or newer). Needed after every fresh clone, because the built pages are not stored in git |
| `cd frontend; npm run dev` | both sites with live reload: http://localhost:5173/ and http://localhost:5173/console/ (backend must be running) |
| `docker compose up --build` | everything in one container: portal at http://localhost:8000/, console at /console/ |
| `python -m src.ask "question"` | policy question and answer only |
| `python -m src.run_ticket --email aisha@example.com "message" --trace` | one ticket through all agents, from the terminal |
| `python -m src.trace_view --last 5` | recent tickets as timelines (the web app's staff console shows the same) |

## Sign-in
| Who | Where | Credentials |
|---|---|---|
| Customer | `/` (customer portal) | create an account on the page, with any email. New accounts get 5 sample orders |
| Reviewer | `/console/` | `reviewer@resolveai.test` and the `STAFF_PASSWORD` from `.env` |
| Administrator | `/console/` | `admin@resolveai.test` and the `STAFF_PASSWORD` from `.env`. Admins can add team members |

There are no ready-made customer accounts. For developers, `DEMO_MODE=1` plus `DEMO_PASSWORD` in `.env` creates logins for the 20 benchmark customers (aisha@example.com and so on) at the next start.

Swagger (`/docs`): call `POST /auth/login` (customer) or `POST /staff/auth/login` (staff) first. The browser keeps the cookie, so the other endpoints then work with "Try it out".

## Test and measure
| Command | What it does |
|---|---|
| `python -m pytest` | all backend tests (no API key needed) |
| `cd frontend; npm test` | web app component tests |
| `python -m evals.run_benchmark --mode scripted --gate evals/thresholds_scripted.json` | safety plumbing check, used by CI |
| `python -m evals.mutation_check` | break the system on purpose and confirm the benchmark notices |
| `python -m evals.run_benchmark --mode real --run-name final` | real LLM run (use `--limit 10` first, `--resume` to continue) |
| `python -m evals.run_benchmark --mode real --resume --run-name final --judge --judge-provider groq` | add LLM-judge reply scores |
| `python -m evals.debug_ticket T031 --mode real` | replay one benchmark ticket and print every agent decision |
| `python -m evals.build_benchmark` | regenerate `data/benchmark.jsonl` |

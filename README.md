<p align="center">
  <img src="frontend/public/odin.svg" width="112" alt="ODIN graph eye logo">
</p>

# ODIN

**Orchestrated Decision-making and Intelligence Network**

ODIN is a local multi-agent workspace for research, analysis and coding. A LangGraph workflow breaks a request into tasks, runs the specialists each task needs and reviews their work before producing a Markdown answer.

[Quick start](#quick-start) · [Workflow](#workflow) · [API](#api) · [Tests](#verify-the-full-project) · [Troubleshooting](#troubleshooting)

## Example run

> Research FastAPI and Django, recommend one for an AI application and write a minimal prediction endpoint.

The planner might assign two research tasks, one per framework. The analyst uses both sets of findings to recommend a framework. The coder then builds the endpoint using that recommendation.

If the reviewer flags the comparison, ODIN reruns the analyst and coder while keeping the research. If the reviewer flags only the code, just the coder runs again. The dashboard lets you inspect each output, open numbered citations and copy the final answer.

## Quick start

Use Python 3.13, uv, Node.js 24, npm and Bash. Start both terminals in the project root. For an offline check without API keys, install the dependencies below and jump to [verification](#verify-the-full-project).

### 1. Set up the backend

```bash
cd backend
uv venv --python 3.13
source .venv/bin/activate
uv pip install -r requirements.lock
cp -n .env.example .env
```

If you already have `backend/.venv`, skip the `uv venv` command. Edit `backend/.env` using the [example file](backend/.env.example) as a guide. Shell variables take precedence.

| Variable | When needed | Purpose |
| --- | --- | --- |
| `GROQ_API_KEY` | All live runs, including plan previews | Authenticates model calls |
| `GROQ_MODEL` | Optional | Selects a tool-calling model. Defaults to `openai/gpt-oss-120b` |
| `TAVILY_API_KEY` | Runs with research tasks | Enables web search |

Keep credentials out of Git. Live runs send the request and agent context to Groq and research queries to Tavily. Calls may incur charges.

Start FastAPI in the same terminal.

```bash
python -m uvicorn app.api:app --host 127.0.0.1 --port 8000
```

### 2. Start the dashboard

In the second terminal, install the frontend dependencies and start Vite.

```bash
cd frontend
npm ci
npm run dev
```

Open the address Vite prints, usually [localhost:5173](http://localhost:5173). Once **API connected** appears, enter a prompt and press **Ctrl + Enter** or select **Run task**. The ODIN logo returns you to the home screen.

### 3. Run from the command line

For a terminal-only run, use the activated environment in `backend`. The first command previews a plan. The second creates and executes a fresh plan.

```bash
python -m app.main --plan-only "Compare FastAPI and Django for an AI app."
python -m app.main "Research FastAPI and Django and build a sample API." > answer.md
```

The CLI writes progress to stderr and the plan or answer to stdout. CLI runs stay separate from dashboard history. ODIN never executes generated code. Review sources and test code independently.

## Workflow

```mermaid
flowchart TD
    Plan[Planner] --> S[Supervisor]
    S -->|Ready task| A[Researcher, analyst or coder]
    A -->|Save output| S
    S -->|All tasks done| R[Reviewer]
    R -->|Rejected and rounds left| D[Queue flagged tasks and dependents]
    D --> S
    R -->|Approved or limit reached| W[Writer]
```

| Role | Responsibility |
| --- | --- |
| Planner | Produces 1–8 tasks. Pydantic validates unique IDs and dependencies on earlier tasks. |
| Supervisor | Selects the first ready task in plan order using deterministic rules. Routing costs no extra model call. |
| Researcher | Searches Tavily and summarizes evidence with source URLs. |
| Analyst | Compares options, states assumptions and recommends an approach. |
| Coder | Generates an implementation, setup instructions and a minimal test. |
| Reviewer | Checks the results and identifies task IDs that need changes. |
| Writer | Combines the results into a Markdown answer and discloses unresolved findings. |

Specialists run sequentially. Each receives the original query and its direct dependencies. Shared graph state tracks the plan, current task, results by ID, review, pending revisions, retry count and final answer.

**Revision policy.** ODIN allows two revision rounds after the initial review. Flagged tasks and their downstream dependents receive the previous output, feedback and updated dependencies. Independent results are reused. Revisions may require additional model calls and searches.

**Reading a run.** The React dashboard polls FastAPI roughly every 1.2 seconds while work is running. SQLite stores the latest snapshot. A completed run means the writer finished. Check the review verdict separately to see whether any issues remain.

## Project structure

| Location | What to look for |
| --- | --- |
| [Agent implementations](backend/app/agents/) | LangChain prompts, Groq calls, review and answer generation |
| [Graph](backend/app/graph/) | LangGraph nodes, shared state, conditional routing and revisions |
| [Schemas](backend/app/schemas/models.py) | Pydantic validation for tasks, plans, results and reviews |
| [Search](backend/app/tools/search.py) | Tavily integration through HTTPX |
| [API](backend/app/api.py) and [storage](backend/app/database.py) | FastAPI background work and SQLAlchemy persistence |
| [CLI](backend/app/main.py) | Command-line entry point and progress reporting |
| [Dashboard](frontend/src/) | React, Vite, Markdown rendering and citation handling |
| [Backend tests](backend/tests/) and [frontend tests](frontend/tests/) | Workflow, API, recovery and rendering checks |

## API

The backend listens at [127.0.0.1:8000](http://127.0.0.1:8000). Explore the [interactive API docs](http://127.0.0.1:8000/docs). Vite forwards requests under `/api` to the backend and strips the prefix.

| Method | Path | Response |
| --- | --- | --- |
| GET | `/health` | Service status and documentation path |
| POST | `/run` | HTTP 202 with a run ID and initial status |
| GET | `/runs/{id}` | Current stage, tasks, outputs, review, timestamps and the answer or error |
| GET | `/runs?limit=20&offset=0` | Recent summaries, newest first. Limit accepts 1–100 and defaults to 30. |

Submit a nonempty query of up to 4,000 characters.

```bash
curl -sS http://127.0.0.1:8000/run \
  -H 'Content-Type: application/json' \
  -d '{"query":"Write a Python API for a task tracker with SQLite."}'
```

Use the returned `id` in place of `1`. Repeat the request until the status changes from `running` to `completed` or `failed`.

```bash
curl -sS http://127.0.0.1:8000/runs/1
```

Inspect `review.approved` and `review.revision_count` when a review is available. A failed run may include a partial draft in `answer`. Read `error` before using it.

> **Local use only.** Keep both servers on loopback and use one API process. The API has no authentication. SQLAlchemy stores prompts and outputs in plaintext in `backend/odin.db`. Closing the browser leaves the run active. Restarting the backend marks interrupted runs as failed. **Edit and rerun** creates a new run.

## Verify the full project

Install the backend dependencies in `backend/.venv` and run `npm ci` in
`frontend` once as described above. Use Python 3.13, Node 24 and Bash.
From the project root, run the following command. No running servers or API
keys are needed.

```bash
./verify.sh
```

The script exits on failure. Expect 30 Python tests, 4 frontend tests and
a successful Vite production build. Tests deliberately trigger provider
errors, including HTTP 413 and 429. Read the final test summaries for results.

- `backend/tests/test_integration.py` posts two tasks through FastAPI in memory.
  Only provider responses are scripted. The test checks LangChain requests,
  LangGraph routing, revised dependencies and SQLite history after reopening
  the database. A second run exercises partial recovery during revision.
- `frontend/tests/dashboard.test.mjs` renders those API responses using React
  server rendering. It checks updated outputs, clickable references and the
  distinction between a final response and a partial draft.
- The script removes temporary fixtures and build output on exit. Tests use
  a separate database. If sockets are blocked, the test runner limits selector
  waits to 20 ms so worker threads can finish. Application settings stay unchanged.

For backend-only tests in a normal terminal, activate the virtual environment
inside `backend` and run `python -m unittest discover -s tests -v`.
For citation tests alone, run `node --test tests/citations.test.mjs` in `frontend`.

## Live demo checklist

Offline checks do not exercise browser interactions, network access, provider
credentials or answer quality. With both servers running, use these steps.

1. Open the Vite URL and check for **API connected**. Visit
   [API health](http://127.0.0.1:8000/health) if it stays offline.
2. Submit “Research FastAPI and Django, recommend one for an AI API and
   write a minimal prediction endpoint.” This example uses both provider keys.
3. Expand agent activity and inspect the evidence, recommendation and code.
   A revision appears only if the reviewer rejects a result. Check the final
   answer for unresolved findings and open a numbered citation to verify it.
4. Refresh the browser, reopen the run from history and check **Copy**.
   Choose **Edit and rerun** to change the prompt. Submitting it creates a new
   run and can incur additional provider charges.

## Troubleshooting

| Symptom | Check |
| --- | --- |
| Vite reports ECONNREFUSED | Start FastAPI on 127.0.0.1 port 8000 and check the health endpoint. |
| Groq returns 401 or 404 | Check the key or model in the environment and restart FastAPI. |
| Research fails | Check the Tavily key, network and available search quota. |
| A partial draft appears | Inspect the failed agent and review notes before relying on saved output. |
| A run was interrupted by restart | Reopen it and choose Edit and rerun. History does not resume graph execution. |

### Groq limits

On HTTP 413 the model client retries once if it can reduce metadata or search excerpts.
It keeps full specialist answers. For HTTP 429 it waits for Retry-After or
uses 5, 10 and 20 seconds when the header is missing. It allows three waits per
agent call and stops if any requested wait exceeds 60 seconds. These transport
retries are separate from the review loop.

If either limit persists after a specialist has finished, CLI stdout contains a
partial draft with completed outputs and any review findings. The process
exits with a failure status. Redirect stdout to a file to retain the draft.
No cross-run checkpoint is stored.

### Large reviews

If the serialized review input exceeds 9,500 bytes or the combined review
still returns HTTP 413 after compaction, ODIN reviews tasks independently.
Long outputs are divided at line boundaries where possible (up to 7,000
characters per section). A section rejected for size is divided again until
it fits or reaches 800 characters. Each review returns a finding for the
Writer and any issues are grouped by task. This can require more calls and
can miss inconsistencies across sections. The Writer uses compact findings
and appends original coding outputs verbatim. If the Writer still
hits HTTP 413, ODIN explicitly labels and returns the reviewed task outputs.

## Author

[Lekhit Zambre](https://github.com/LeZScripts)

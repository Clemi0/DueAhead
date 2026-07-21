# DueAhead

> Your deadlines don’t move. Your plan should.

DueAhead is an adaptive academic risk and recovery planner. It answers a question
that calendars and deadline lists do not: **can the remaining work actually fit
before its deadlines?**

This first vertical slice is intentionally narrow. It uses a synthetic,
provenance-aware syllabus fixture, requires the user to verify every extracted
field, allocates flexible daily study sessions, identifies a mathematical
capacity deficit, explains each session from scheduling facts, and repairs the
smallest possible part of the plan after one missed session.

No LLM performs scheduling. Unverified extraction proposals never enter the
engine.

## What the demo proves

The bundled midterm-crunch scenario has three assessments and a visible 15%
safety reserve. With the default availability:

- CSC263's five hours fit before its deadline.
- STA302 is two hours short in week one.
- PSY220 adds another three hours and thirty minutes of unallocated work.
- Missing today's first 90-minute block raises the honest total shortfall from
  5h 30m to 7h while every unaffected session remains unchanged.

The dates move relative to the day the demo is opened, so the scenario remains
usable without maintaining fixture dates.

## Architecture

The repository keeps the technically important code independent from its web
framework:

- `backend/src/dueahead/engine.py` contains deterministic capacity,
  earliest-deadline-first allocation, risk classification, explanations, and
  stable missed-session recovery.
- `backend/src/dueahead/models.py` defines strict request, domain, and result
  contracts with Pydantic.
- `backend/src/dueahead/fixtures.py` models extraction proposals with source
  page, quote, confidence, and verification status.
- `backend/src/dueahead/api.py` is a thin, stateless FastAPI adapter.
- `frontend/app/page.tsx` implements the TypeScript verification, capacity,
  reality-check, and recovery journey.

The production container exports the Next.js interface as static assets and
serves it from FastAPI. This gives the public sample one deployable service
without coupling the Python engine to the UI.

## Scheduling model

1. Protected days have zero usable capacity.
2. The safety reserve is removed and capacity is rounded down to 15-minute
   increments.
3. Verified assessments are ordered by official deadline, lower slack, higher
   grade weight, and stable ID.
4. Work is allocated to the earliest eligible day in sessions of 30–120
   minutes.
5. Work that cannot be placed before its official deadline stays explicitly
   unallocated.
6. Risk is `Infeasible` only when the engine has unallocated work due in that
   week. Other states are explainable utilization/slack heuristics.
7. After a miss, every other valid session is preserved. The missed work uses
   only later free capacity before its deadline; otherwise the new deficit is
   reported.

This is a heuristic planner, not an optimizer. Its ordering and failure states
are deliberately understandable and testable.

## Run locally

Requirements:

- Python 3.12 or newer
- Node.js 22 or newer

Start the API:

```bash
cd backend
python3 -m venv .venv
.venv/bin/pip install -e '.[dev]'
.venv/bin/uvicorn dueahead.api:app --reload
```

In another terminal, start the interface:

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:3000`. The frontend uses `http://localhost:8000` by
default. Set `NEXT_PUBLIC_API_URL` before building if the API lives elsewhere.

## Tests

Run the Python unit, integration, and property tests:

```bash
backend/.venv/bin/pytest backend --cov=dueahead
```

The property tests check conservation of effort, determinism, monotonicity when
capacity or effort changes, and schedule constraints. API tests prove the
verification boundary and full plan-to-replan flow.

Run lint, the production TypeScript build, and the desktop/mobile browser
journey:

```bash
cd frontend
npm run lint
npm run build
npx playwright install chromium
npm run test:e2e
```

## Deploy

`render.yaml` and the root `Dockerfile` define a single-service deployment.
Create a Render Blueprint from this repository, or build it anywhere Docker is
supported:

```bash
docker build -t dueahead .
docker run --rm -p 8000:8000 dueahead
```

The deployed interface and API then share one origin. The service stores no
personal data, uploaded documents, credentials, or calendar-feed URLs.

## Scope

This sample deliberately excludes authentication, a database, real PDF upload,
production LLM extraction, calendar integration, exact clock-time blocks, and
adaptive effort learning. Those features should be added only after validating
that students understand and act on the feasibility ledger.

## License

MIT

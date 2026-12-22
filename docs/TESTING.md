# Testing

The project has four layers. Run them in this order: each one narrows down where a problem is.

| Layer | What it proves | Needs internet or API key? | Command |
|---|---|---|---|
| Backend unit and workflow tests | Each agent, the critic loop, budget maths, storage, PDF, chat rules | No | `cd backend && python -m pytest -q` |
| End-to-end test | The whole journey through the HTTP API: plan, dashboard, map, chat, undo, PDF, delete | No (fakes) | included in the command above, file `tests/test_e2e.py` |
| Frontend tests | Forms, live progress, charts, chat, My trips, map | No (mocked API) | `cd frontend && npx vitest run` |
| Live smoke test | The real services answer, and a real plan completes | Yes (Gemini key, internet) | start the backend, then `python smoke_test.py` |

CI (`.github/workflows/ci.yml`) runs the first three layers on every push.

## When something breaks

1. Run `python smoke_test.py`. It names the failing service or step.
2. Check `GET /dev/api-status` for live service health.
3. Look at the planning job's log: `GET /trips/jobs/{job_id}` lists every agent step with its status and message.
4. If the bug is reproducible without the internet, write a regression test first (see `tests/test_regressions.py` for the pattern), watch it fail, then fix it.

## Adding a regression test

Each bug fix gets a test that fails on the old code. Check this yourself by putting the old line back and confirming the test fails before restoring the fix.

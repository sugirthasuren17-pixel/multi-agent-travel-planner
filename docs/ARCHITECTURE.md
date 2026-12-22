# Architecture

Wayfinder plans trips with several AI agents that share one state object. Each agent does one job, and a rule-based Critic checks the result and sends problems back to the agent responsible. Every figure that comes from an AI is labelled as an estimate.

## System overview

```mermaid
flowchart LR
  subgraph Browser
    UI[React app<br/>planning form, live control room,<br/>dashboard, map, My trips]
  end
  subgraph Backend [FastAPI backend]
    API[REST API<br/>accounts, trips, jobs, chat, PDF]
    JOBS[Background job runner]
    GRAPH[LangGraph workflow<br/>8 agents + Critic loop]
    SVC[Service layer<br/>Gemini, Open-Meteo, Nominatim,<br/>OSRM, Overpass, cache, HTTP retries]
  end
  DB[(PostgreSQL<br/>users, trips, chat)]
  EXT[[External services<br/>Gemini API, Open-Meteo,<br/>OpenStreetMap, OSRM]]

  UI -- "HTTPS + sign-in token" --> API
  API --> JOBS --> GRAPH
  GRAPH --> SVC --> EXT
  API --> DB
  JOBS --> DB
```

The agent graph is exported from the real code to [`workflow.md`](workflow.md) by `backend/export_diagram.py`, so the diagram always matches what runs.

## The agents

| Agent | Uses AI? | What it does |
|---|---|---|
| Orchestrator | No (rules) | Splits the request into subtasks, picks the destination, and records final status |
| Destination Research | Yes | Suggests destinations as validated structured output; OpenStreetMap supplies coordinates |
| Weather Intelligence | Partly | Real forecast or past-year weather from Open-Meteo; rules flag risks; AI writes advice |
| Places Lookup | No | Real attractions and lodging near the destination from OpenStreetMap (location only) |
| Transportation | Yes | Compares travel options, using the real road distance from OSRM |
| Accommodation | Yes | Recommends types of stay and areas; never names or prices specific hotels as bookable |
| Itinerary Planning | Yes | Writes day-by-day plans; matches real places; recalculates travel time from coordinates |
| Budget Optimisation | No (arithmetic) | Totals costs, picks the best fitting combination, produces price scenarios |
| Travel Critic | No (rules) | Eight checks (schedule, budget, weather, interests, travel time, and more); sends problems back to the responsible agent, up to two revisions |

Parallel steps: transport and accommodation run at the same time after places are loaded, and the itinerary waits for both.

## Shared state

All agents read and write one `TripState` dictionary. Log entries are appended, so the full history survives every step. The state is saved as JSON in the database and restored exactly, including every typed model, so a saved trip can be reopened, changed and undone.

## Planning request flow

1. The browser posts the trip to `POST /trips/jobs` and receives a job ID immediately.
2. The job runs the workflow in a background thread and records each agent step.
3. The browser polls `GET /trips/jobs/{id}` every 1.5 seconds and shows the steps as they happen.
4. When the job finishes, the plan is saved to the database under the user's account.

Background jobs keep long AI runs from being cut off by proxies or closed connections.

## Chat and changes

A chat message goes to one AI call that returns a structured intent (for example "change budget" or "explain stay"). Ordinary code then checks the intent against a fixed list and carries it out. The AI cannot take an action outside that list, and booking requests are always refused in code. Simple commands ("undo", "compare destinations", "budget 30000") still work when the AI is unavailable.

## Failure handling

- **Retries and backoff** on every web call, with Gemini's own suggested wait time when rate limited.
- **Fallback models** when the main model is overloaded or its daily quota is used up.
- **Graceful degradation:** a failed agent is logged as `failed` or `fallback`, and the workflow continues with what it has. The Critic then reports what's missing.
- **Caching** of geocoding, weather, routes and places, so repeat runs are faster and cheaper.
- **Failed edits leave the plan untouched.** A change only replaces the stored plan after it succeeds.

## Security model

- **Accounts:** passwords are stored as salted scrypt hashes. Sign-in returns a token signed with HMAC-SHA256 that expires after 72 hours by default.
- **Privacy:** every trip and job lookup is limited to its owner. Another user's trip is reported as "not found", so trip IDs cannot be used to check whether a trip exists.
- **Production safety:** the API refuses to start without a strong `SECRET_KEY` when `APP_ENV=production`. Development-only test endpoints are not registered in production.
- **Secrets:** API keys live in environment variables, never in code. `.env` is git-ignored.
- **Input limits:** every request body is validated (lengths, ranges, dates) before any work happens.
- **Honest limits:** there is no rate limiting on sign-in attempts and no email verification or password reset yet. See the README.

## Data and privacy

Trips contain the planned itinerary, the chat history and the trip details you entered. Nothing is booked or paid for. The app sends trip details to Gemini to produce plans; check Google's terms for the API you use before entering personal information.

## Key decisions

- **LangGraph for the workflow** because it makes the agent graph, the parallel steps and the revision loop explicit and testable.
- **Rules for the Critic and the budget** because checks must be predictable and testable. AI is used where judgement or writing is needed.
- **Structured outputs** from Gemini (Pydantic schemas), with validation, so malformed AI output is caught rather than displayed.
- **SQLAlchemy** so the same code runs on SQLite locally and PostgreSQL in production.
- **Background jobs in memory** for live progress. Finished plans are saved to the database, so a restart loses only plans still being made.
- **Standard-library security** (scrypt, HMAC) so there are fewer dependencies to keep updated.

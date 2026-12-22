# Wayfinder: Multi-Agent AI Travel Planner

Wayfinder plans trips with a team of AI agents. You say where you're going, when, and with what budget. A destination researcher, weather analyst, transport and accommodation agents, an itinerary planner and a budget optimiser work on the plan. Then a Travel Critic checks it against explicit rules and sends problems back to the agent responsible, before you see the result.

Every price and duration is labelled as an estimate. Nothing is booked. The app never makes a booking or payment.

> **Status:** a working full-stack portfolio project. Deployment steps are in [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).

## What it does

- **Plans a trip in the background** while you watch the agents work: each step appears live, with its status and the data source it used.
- **Builds a day-by-day itinerary** with real places from OpenStreetMap, travel times computed from coordinates, and weather-aware indoor/outdoor choices.
- **Shows the budget** as charts, with price scenarios (budget, balanced, comfort) and what-if savings.
- **Explains every decision** in plain language, with the evidence and the rejected options.
- **Lets you change the plan** by chat ("make day 2 cheaper", "add a boat ride", "compare destinations") or with buttons. Changes can be undone.
- **Maps the trip** with routes, numbered stops and distances between them.
- **Keeps your trips** in an account: rename, copy, export as PDF, delete.

## How it's built

| Layer | Technology |
|---|---|
| AI and agents | Google Gemini (structured outputs), LangGraph, a rule-based Critic |
| Real-world data | Open-Meteo (weather), OpenStreetMap via Nominatim and Overpass (places), OSRM (road routes) |
| Backend | Python, FastAPI, Pydantic, SQLAlchemy, PostgreSQL (SQLite locally) |
| Frontend | React, Vite, Tailwind CSS, Recharts, Leaflet, Framer Motion |
| Quality | pytest (112+ tests), Vitest and Testing Library, GitHub Actions CI |
| Deployment | Docker, Render (API, database and website from one Blueprint) |

Architecture, agent details and security model: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md). The agent graph: [docs/workflow.md](docs/workflow.md).

## Run it on your computer

You need Python 3.12, Node.js 20 or newer, and a Gemini API key from Google AI Studio.

```bash
# Backend
cd backend
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env            # then add your GEMINI_API_KEY
uvicorn app.main:app --reload

# Frontend (in a second terminal)
cd frontend
npm install
npm run dev
```

Open http://localhost:5173, create an account, and plan a trip.

## Tests

```bash
cd backend && python -m pytest -q          # unit, workflow, end-to-end, privacy and PDF tests
cd frontend && npx vitest run              # components, pages, sign-in and routing
```

The tests use fake AI and network responses, so they run without a key or internet. `backend/smoke_test.py` checks a running backend against the real services. See [docs/TESTING.md](docs/TESTING.md).

## Project structure

```
backend/
  app/
    agents/       the eight agents (one file each)
    graph/        LangGraph workflow, replanning, chat controller
    services/     Gemini, weather, routing, places, storage, PDF, auth
    api/          HTTP routes: accounts, trips, jobs
    db/           database tables and connection
  tests/          pytest suite
frontend/
  src/pages/      planning form, live run, dashboard, My trips, map, sign-in
  src/components/ agent room, budget charts, chat, itinerary, map
  tests/          Vitest suite
docs/             architecture, deployment, testing, agent workflow diagram
render.yaml       one-click deployment blueprint
```

## Honest limitations

- **Estimates, not bookings.** Prices and durations come from AI general knowledge. Hotel availability and live fares are not checked.
- **Free AI tier.** Planning can take 1 to 3 minutes and can hit quota limits. The app says so instead of failing silently.
- **Sign-in is basic.** There's no email verification, password reset, or limit on sign-in attempts yet. These are the next things to add before wider use.
- **Live progress is in memory.** A server restart during planning loses that job (the saved trips remain).
- **Map and place data depend on public servers,** which are sometimes slow. The app falls back to labelled estimates.
- **Single region.** Places, weather and routing work anywhere, but the planner's prompts and cost guidance were tuned mainly for India.

## What I'd build next

- Sign-in hardening: email verification, password reset, and rate limiting.
- Sharing a trip read-only with a link.
- Real hotel and fare data through licensed providers, with live availability.
- Background worker queue so planning survives restarts.

## Author

Sugirtha S. AI and Data Science, SRM TRP Engineering College.
[LinkedIn](https://linkedin.com/in/sugirthas-3676a337b)

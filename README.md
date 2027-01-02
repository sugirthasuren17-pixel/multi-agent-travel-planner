# Wayfinder – Multi-Agent AI Travel Planner

Wayfinder is a full-stack AI-powered travel planning application that uses multiple specialized AI agents to research, compare and build personalized travel plans.

Users provide their destination preferences, travel dates, starting location, number of travellers and budget. Wayfinder coordinates multiple agents to generate a day-by-day itinerary, estimate expenses, compare travel options and review the final plan.

A dedicated **Travel Critic** evaluates the generated plan and sends issues back to the relevant agents for revision before approval.

> **Project status:** Completed and deployed full-stack portfolio project.  
> Wayfinder provides travel planning and estimates. It does not make bookings or payments.

## Live application

- **Live website:** [Wayfinder – Open application](https://wayfinder-web-s6ns.onrender.com/)
- **GitHub repository:** [View source code](https://github.com/sugirthasuren17-pixel/multi-agent-travel-planner)
- ## Application screenshots

### Homepage
![Wayfinder homepage](docs/screenshots/01-homepage.png)

### Plan your trip
![Default trip planning](docs/screenshots/02-plan-trip-default.png)

![Kochi trip planning](docs/screenshots/03-plan-trip-kochi.png)

### Kochi trip overview
![Kochi trip overview](docs/screenshots/10-kochi-trip-overview.jpg)

### Destination insights
![Why this destination](docs/screenshots/04-why-this-destination.png)

![Destination comparison](docs/screenshots/05-destination-comparison.png)

### Trip itinerary and map
![Generated itinerary](docs/screenshots/06-itinerary.png)

![Interactive trip map](docs/screenshots/07-interactive-trip-map.png)

### Multi-agent execution
![Agent execution steps](docs/screenshots/08-agent-execution-steps.png)

## Key features

- **Multi-agent trip planning:** Specialized agents collaborate to research destinations, weather, accommodation, transportation, itinerary and budget.
- **Destination comparison:** Compare destinations using suitability scores, estimated daily costs, road distances and weather.
- **Weather-aware itinerary:** Generate day-wise activities with consideration for weather and travel time.
- **Real-world places:** Uses OpenStreetMap data to identify attractions and map matched itinerary activities.
- **Transportation comparison:** Compare train, bus and road travel options.
- **Accommodation options:** View estimated stay options and compare costs.
- **Budget optimisation:** See expense breakdowns, budget scenarios and potential savings.
- **Travel Critic:** Reviews the plan, identifies problems and requests revisions from the responsible agents.
- **Decision explanations:** Understand why destinations, transport and accommodation options were selected.
- **Interactive trip map:** Explore mapped stops, routes and distances.
- **PDF export:** Download a structured trip plan.
- **Trip management:** Create an account, save trips, rename them, reopen them and manage saved plans.
- **Interactive plan updates:** Modify a plan using the available chat and dashboard controls.

## Technology stack

| Layer | Technologies |
|---|---|
| Frontend | React, Vite, Tailwind CSS |
| Backend | Python, FastAPI, Pydantic |
| AI orchestration | LangGraph |
| AI providers | Google Gemini, FreeLLMAPI-compatible provider |
| Database | PostgreSQL, SQLite for local development |
| Mapping | Leaflet, React Leaflet |
| Places | OpenStreetMap, Nominatim, Overpass |
| Weather | Open-Meteo |
| Routing | OSRM |
| Charts | Recharts |
| PDF generation | ReportLab |
| Testing | pytest, Vitest, Testing Library |
| Deployment | Docker, Render, GitHub Actions |

## Multi-agent architecture

Wayfinder uses a coordinated workflow in which specialized agents perform individual tasks and share their results through a central orchestration process.

The main workflow includes:

1. **Orchestrator:** Coordinates the planning workflow.
2. **Destination Research Agent:** Researches and compares destination options.
3. **Weather Agent:** Retrieves weather information for the travel dates.
4. **Places Agent:** Finds attractions and relevant places.
5. **Accommodation Agent:** Researches possible accommodation options.
6. **Transportation Agent:** Compares transportation options.
7. **Itinerary Agent:** Builds the day-wise travel schedule.
8. **Budget Agent:** Calculates estimated expenses and budget scenarios.
9. **Travel Critic:** Reviews the plan and requests revisions when necessary.

The workflow can revisit an agent when the Travel Critic identifies an issue.

For more details, see:
- [Architecture documentation](docs/ARCHITECTURE.md)
- [Agent workflow](docs/workflow.md)

## Project structure

```text
multi-agent-travel-planner/
│
├── backend/
│   ├── app/
│   │   ├── agents/
│   │   ├── graph/
│   │   ├── services/
│   │   ├── api/
│   │   └── db/
│   ├── tests/
│   ├── requirements.txt
│   └── .env.example
│
├── frontend/
│   ├── src/
│   │   ├── pages/
│   │   └── components/
│   ├── tests/
│   └── package.json
│
├── docs/
├── render.yaml
└── README.md
```

## Run locally

### Prerequisites

- Python 3.12 or newer
- Node.js 20 or newer
- npm
- A Google Gemini API key, or credentials for a compatible AI provider

### 1. Clone the repository

```bash
git clone https://github.com/sugirthasuren17-pixel/multi-agent-travel-planner.git

cd multi-agent-travel-planner
```

### 2. Set up the backend

```powershell
cd backend

python -m venv .venv

.venv\Scripts\Activate.ps1

pip install -r requirements.txt

Copy-Item .env.example .env
```

Add your API credentials and configuration to `backend/.env`.

Example configuration:

```env
GEMINI_API_KEY=your_gemini_api_key
LLM_PROVIDER=auto

# Optional OpenAI-compatible provider
FREELLMAPI_KEY=
FREELLMAPI_BASE_URL=https://freellmapi.com/v1
FREELLMAPI_MODEL=

# Local development database
DATABASE_URL=sqlite:///./travel.db
```

Keep your API keys and secret values private. Never commit `.env` files to GitHub.

Start the backend:

```powershell
uvicorn app.main:app --reload
```

### 3. Set up the frontend

Open another terminal:

```powershell
cd frontend

npm install

npm run dev
```

Open the local application at:

`http://localhost:5173`

## Testing

### Backend

Run from the backend directory:

```powershell
python -m pytest -v
```

The backend suite has successfully collected 128 tests in the completed project verification.

### Frontend

Run from the frontend directory:

```powershell
npx vitest run
```

The tests cover frontend components, pages and application workflows.

## Deployment

Wayfinder is deployed using Render.

The deployment architecture includes:

- FastAPI backend service
- React frontend static site
- PostgreSQL database

The repository includes `render.yaml` for the Render Blueprint configuration.

See [Deployment documentation](docs/DEPLOYMENT.md) for setup details.

## Limitations

- **Estimated information:** Travel costs, fares and accommodation prices are estimates, not guaranteed live prices.
- **No bookings:** The application does not reserve hotels, purchase tickets or process payments.
- **AI availability:** External AI providers can experience timeouts, rate limits or quota restrictions.
- **Place matching:** Not every generated itinerary activity will match an available OpenStreetMap location.
- **External services:** Weather, mapping and routing depend on external public services.
- **Planning persistence:** Active planning progress is held in memory and may be lost if the backend restarts during a job.
- **Security:** Account functionality is implemented, but additional hardening such as password recovery and email verification would be needed before wider production use.

## Future improvements

- Integration with licensed hotel and transportation providers for live availability and pricing.
- Email verification and password recovery.
- Background job processing for more resilient planning.
- Shareable trip links.
- Improved place matching and map marker interactions.

## Author

**Sugirtha S.**

B.Tech – Artificial Intelligence and Data Science  
SRM TRP Engineering College

[LinkedIn](https://linkedin.com/in/sugirthas-3676a337b)

---

*Wayfinder – Plan smarter. Travel better.*

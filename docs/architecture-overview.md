# Wayfinder – System Architecture Diagram

This diagram follows the implementation described in [ARCHITECTURE.md](ARCHITECTURE.md) and the generated LangGraph graph in [workflow.md](workflow.md).

## System overview

```mermaid
flowchart LR
    subgraph Browser
        UI[React application<br/>Planning form · Live control room<br/>Dashboard · Map · My Trips]
    end

    subgraph Backend[FastAPI backend]
        API[REST API<br/>Accounts · Trips · Jobs · Chat · PDF]
        JOBS[Background job runner]
        GRAPH[LangGraph workflow]
        STATE[(Shared TripState)]
        SERVICES[Service layer<br/>AI · Weather · Places · Routing<br/>Cache · HTTP retries]
    end

    DB[(PostgreSQL<br/>Users · Trips · Chat)]

    subgraph External[External services]
        GEMINI[Gemini / compatible AI provider]
        WEATHER[Open-Meteo]
        OSM[OpenStreetMap<br/>Nominatim · Overpass]
        OSRM[OSRM]
    end

    UI <-->|HTTPS + sign-in token| API
    API --> JOBS
    JOBS --> GRAPH
    GRAPH <--> STATE
    GRAPH --> SERVICES
    API <--> DB
    JOBS <--> DB
    SERVICES --> GEMINI
    SERVICES --> WEATHER
    SERVICES --> OSM
    SERVICES --> OSRM
```

## Agent workflow

The planning workflow uses a shared trip state. Transportation and accommodation are run in parallel after places are loaded. Itinerary planning waits for both results. The rule-based Travel Critic checks the plan and can send issues back for revisions.

```mermaid
flowchart TD
    START([Start]) --> ORCH[Orchestrator]
    ORCH --> DEST[Destination Research]
    DEST --> WEATHER[Weather Intelligence]
    WEATHER --> SELECT[Select Destination]
    SELECT --> PLACES[Places Lookup]
    PLACES --> TRANS[Transportation]
    PLACES --> ACC[Accommodation]
    TRANS --> ITIN[Itinerary Planning]
    ACC --> ITIN
    ITIN --> BUDGET[Budget Optimisation]
    BUDGET --> CRITIC[Travel Critic]
    CRITIC -. "revise" .-> TRANS
    CRITIC -. "revise" .-> ACC
    CRITIC -. "revise" .-> ITIN
    CRITIC --> FINAL[Finalize]
    FINAL --> END([End])
```

## Important implementation notes

- Agents share one `TripState` dictionary; the state and agent logs are persisted with the trip.
- The browser starts a planning job and polls for progress while the background job runs.
- The Travel Critic uses rule-based checks and permits up to two revisions.
- AI-generated figures are presented as estimates. Wayfinder does not book or pay for travel services.
- The exact workflow graph is generated from the LangGraph implementation by `backend/export_diagram.py`; see [workflow.md](workflow.md).

import sys
from datetime import date, timedelta

from app.agents.destination import destination_agent
from app.agents.weather import weather_agent
from app.schemas.trip import TripRequest

# Default: a trip next week (live forecast). Use --far for a trip 60 days away (historical estimate).
days_ahead = 60 if "--far" in sys.argv else 7
start = date.today() + timedelta(days=days_ahead)

request = TripRequest(
    origin="Chennai, India",
    start_date=start,
    end_date=start + timedelta(days=3),
    budget=40000,
    currency="INR",
    travellers=2,
    interests=["nature", "food", "culture"],
    accommodation_pref="mid-range",
    transport_pref="train or bus",
)

state = {"request": request, "agent_log": []}

for agent in (destination_agent, weather_agent):
    update = agent(state)
    logs = update.pop("agent_log", [])
    state.update(update)
    state["agent_log"] = state["agent_log"] + logs

print("\n=== DESTINATIONS ===")
for d in state.get("destinations", []):
    coords = f"{d.latitude:.3f}, {d.longitude:.3f}" if d.latitude is not None else "no coordinates"
    print(f"- {d.name}, {d.country} | score {d.suitability_score}/10 | ~{d.typical_daily_cost_per_person:,.0f}/day/person (estimate) | {coords}")
    print(f"  Why: {d.why_it_fits}")

print("\n=== WEATHER ===")
for w in state.get("weather", []):
    print(f"- {w.destination} [{w.data_quality}] high {w.avg_max_c}°C, low {w.avg_min_c}°C, rain {w.total_rain_mm} mm")
    print(f"  {w.note}")
    for risk in w.risks:
        print(f"  RISK: {risk}")
    if w.advice:
        print(f"  Advice: {w.advice.summary}")

print("\n=== AGENT LOG ===")
for entry in state["agent_log"]:
    print(f"[{entry.status:9}] {entry.agent:22} {entry.duration_ms:>5} ms  {entry.message}")
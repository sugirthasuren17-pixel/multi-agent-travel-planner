"""Runs the full multi-agent workflow from the terminal and prints each step as it finishes.

  python run_graph.py          trip next week (live forecast)
  python run_graph.py --far    trip 60 days away (historical weather estimate)
"""
import sys
import time
from datetime import date, timedelta

from app.graph.workflow import trip_graph
from app.schemas.trip import TripRequest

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

initial = {"request": request, "agent_log": [], "revision_count": 0, "feedback": {}}
seen = 0
final = initial
began = time.monotonic()

print("Running the agents...\n")
for state in trip_graph.stream(initial, config={"recursion_limit": 50}, stream_mode="values"):
    final = state
    for entry in state["agent_log"][seen:]:
        took = f" ({entry.duration_ms / 1000:.0f}s)" if entry.duration_ms >= 1000 else ""
        print(f"[{entry.status:9}] {entry.agent:22} {entry.message}{took}")
    seen = len(state["agent_log"])

print(f"\nFinished in {time.monotonic() - began:.0f} seconds")

summary = final.get("summary", {})
print(f"\n=== RESULT: {summary.get('status', '?').upper()} ===")

dest = final.get("selected_destination")
if dest:
    print(f"Destination: {dest.name}, {dest.country}")
    transports = final.get("transport_options", [])
    stays = final.get("stay_options", [])
    budget = final.get("budget")
    if budget and transports:
        t = transports[budget.selected_transport_index]
        print(f"Transport:   {t.mode}, about {t.duration_hours:g} h, ~{t.cost_per_person_round_trip:,.0f} per person round trip (estimate)")
    if budget and stays:
        s = stays[budget.selected_stay_index]
        print(f"Stay:        {s.stay_type} in {s.area}, ~{s.price_per_room_per_night:,.0f} per room per night (estimate)")

print("\n=== ITINERARY (* = travel time computed from real coordinates) ===")
for day in final.get("itinerary", []):
    print(f"Day {day.day_number} ({day.day_date}) - {day.theme} [{day.weather_note}]")
    for a in day.activities:
        where = "indoor " if a.indoor else "outdoor"
        real = " [real place]" if a.place_name else ""
        calc = "*" if a.travel_source.startswith("computed") else ""
        print(f"   {a.time_slot:9} {a.title}{real} ({a.duration_hours:g} h, {where}, ~{a.cost_per_person:,.0f} pp, {a.travel_minutes_from_previous}{calc} min travel)")

budget = final.get("budget")
if budget:
    print(f"\n=== BUDGET ({budget.currency}, all estimates) ===")
    for label in ("transport", "accommodation", "food", "activities", "local_transport", "miscellaneous"):
        print(f"  {label:16} {getattr(budget, label):>10,.0f}")
    print(f"  {'TOTAL':16} {budget.total_estimated:>10,.0f}   of {budget.total_budget:,.0f}   (remaining {budget.remaining:,.0f})")
    for line in budget.optimisations + budget.suggestions:
        print(f"  - {line}")

if budget:
    print("\n  Biggest costs:")
    for item in budget.top_costs:
        print(f"    {item.amount:>9,.0f}  {item.label}")
    print("\n  Price scenarios for the same itinerary:")
    for sc in budget.alternatives:
        fit = "fits" if sc.fits_budget else "over budget"
        print(f"    {sc.label:18} {sc.total_estimated:>9,.0f} ({sc.difference_vs_selected:+,.0f}, {fit})  {sc.transport_mode} + {sc.stay_type}")
    if budget.what_if:
        print("\n  What-if savings:")
        for line in budget.what_if:
            print(f"    - {line}")

critic = final.get("critic")
if critic:
    print(f"\n=== CRITIC: {critic.summary} ===")
    for issue in critic.issues:
        print(f"  [{issue.severity}] {issue.category}: {issue.message}")

print(f"\nRevisions used: {final.get('revision_count', 0)}")

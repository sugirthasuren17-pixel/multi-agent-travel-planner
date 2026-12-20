"""Plans a trip, then edits it: regenerates day 2, then lowers the budget. Run: python run_replan.py"""
from datetime import date, timedelta

from app.graph import replan
from app.graph.workflow import run_trip
from app.schemas.trip import TripRequest

start = date.today() + timedelta(days=7)
request = TripRequest(
    origin="Chennai, India", start_date=start, end_date=start + timedelta(days=3), budget=40000,
    travellers=2, interests=["nature", "food", "culture"], transport_pref="train or bus",
)


def show(title, state):
    budget = state["budget"]
    print(f"\n=== {title} ===")
    print(f"Status: {state['final_status']} | total {budget.total_estimated:,.0f} of {budget.total_budget:,.0f} {budget.currency} | revisions {state['revision_count']}")
    for day in state["itinerary"]:
        print(f"  Day {day.day_number}: {day.theme}: " + ", ".join(a.title for a in day.activities))
    for issue in state["critic"].issues:
        print(f"  [{issue.severity}] {issue.message}")


print("Planning the trip (this takes a minute)...")
plan = run_trip(request)
show("ORIGINAL PLAN", plan)

print("\nRegenerating day 2 with a new instruction...")
plan = replan.regenerate_day(plan, 2, "Make this a relaxed day focused on local food and cheap activities")
show("AFTER REGENERATING DAY 2", plan)

new_budget = round(request.budget * 0.7)
print(f"\nLowering the budget to {new_budget:,}...")
plan = replan.change_budget(plan, new_budget)
show(f"AFTER CHANGING BUDGET TO {new_budget:,}", plan)

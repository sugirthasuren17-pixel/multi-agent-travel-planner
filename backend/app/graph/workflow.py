from langgraph.graph import END, START, StateGraph

from app.agents.accommodation import accommodation_agent
from app.agents.budget import budget_agent
from app.agents.critic import critic_agent
from app.agents.destination import destination_agent
from app.agents.itinerary import itinerary_agent
from app.agents.places import places_lookup
from app.agents.orchestrator import orchestrator_finalize, orchestrator_plan, orchestrator_select
from app.agents.transport import transport_agent
from app.agents.weather import weather_agent
from app.graph.state import TripState
from app.schemas.trip import TripRequest


def after_destination(state: TripState) -> str:
    """If research found nothing there is nothing to plan, so skip to the end."""
    return "weather_agent" if state.get("destinations") else "finalize"


def after_critic(state: TripState) -> str:
    """The Critic decides where the workflow goes next."""
    return state["next_step"]


def build_graph(entry: str = "orchestrator"):
    """`entry` lets a replan start part-way through (for example at the budget step)."""
    # Node names must differ from state keys, which is why agents end in "_agent".
    g = StateGraph(TripState)

    g.add_node("orchestrator", orchestrator_plan)
    g.add_node("destination_agent", destination_agent)
    g.add_node("weather_agent", weather_agent)
    g.add_node("select_destination", orchestrator_select)
    g.add_node("places_lookup", places_lookup)
    g.add_node("transport_agent", transport_agent)
    g.add_node("accommodation_agent", accommodation_agent)
    g.add_node("itinerary_agent", itinerary_agent)
    g.add_node("budget_agent", budget_agent)
    g.add_node("critic_agent", critic_agent)
    g.add_node("finalize", orchestrator_finalize)

    g.add_edge(START, entry)
    g.add_edge("orchestrator", "destination_agent")
    g.add_conditional_edges("destination_agent", after_destination, ["weather_agent", "finalize"])
    g.add_edge("weather_agent", "select_destination")

    # Transport and accommodation run in parallel, then both feed the itinerary.
    g.add_edge("select_destination", "places_lookup")
    g.add_edge("places_lookup", "transport_agent")
    g.add_edge("places_lookup", "accommodation_agent")
    g.add_edge("transport_agent", "itinerary_agent")
    g.add_edge("accommodation_agent", "itinerary_agent")

    g.add_edge("itinerary_agent", "budget_agent")
    g.add_edge("budget_agent", "critic_agent")

    # The revision loop: the Critic can send work back to an earlier agent.
    g.add_conditional_edges(
        "critic_agent",
        after_critic,
        ["transport_agent", "accommodation_agent", "itinerary_agent", "finalize"],
    )
    g.add_edge("finalize", END)
    return g.compile()


trip_graph = build_graph()


def run_trip(request: TripRequest, notes: list | None = None) -> dict:
    initial = {"request": request, "agent_log": list(notes or []), "critic_history": [], "revision_count": 0, "feedback": {}}
    return trip_graph.invoke(initial, config={"recursion_limit": 50})

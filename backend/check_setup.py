from typing import TypedDict

from google import genai
from langgraph.graph import END, START, StateGraph

from app.config import settings


# ---- Test 1: Gemini API ----
print("Test 1: Gemini API")
if not settings.gemini_api_key:
    raise SystemExit("No GEMINI_API_KEY found. Check backend/.env")

client = genai.Client(api_key=settings.gemini_api_key)
response = client.models.generate_content(
    model=settings.gemini_model,
    contents="Reply with exactly these words: Travel agents online",
)
print("  Gemini says:", response.text.strip())


# ---- Test 2: LangGraph with shared state ----
print("Test 2: LangGraph")


class TripState(TypedDict):
    log: list[str]


def research_agent(state: TripState):
    return {"log": state["log"] + ["Research agent: found destinations"]}


def critic_agent(state: TripState):
    return {"log": state["log"] + ["Critic agent: plan approved"]}


graph = StateGraph(TripState)
graph.add_node("research", research_agent)
graph.add_node("critic", critic_agent)
graph.add_edge(START, "research")
graph.add_edge("research", "critic")
graph.add_edge("critic", END)

result = graph.compile().invoke({"log": []})
for line in result["log"]:
    print("  ", line)

print("\nAll checks passed.")
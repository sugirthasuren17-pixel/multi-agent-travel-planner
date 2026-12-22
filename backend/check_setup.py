from typing import TypedDict

from langgraph.graph import END, START, StateGraph
from openai import OpenAI

from app.config import settings


# ---- Test 1: LLM API ----
print("Test 1: LLM API")
provider = settings.llm_provider.lower().strip()
use_freellmapi = provider == "freellmapi" or (
    provider == "auto" and not settings.gemini_api_key and bool(settings.freellmapi_key)
)

if use_freellmapi:
    if not settings.freellmapi_key:
        raise SystemExit("No FREELLMAPI_KEY found. Check backend/.env")
    if not settings.freellmapi_model:
        raise SystemExit("No FREELLMAPI_MODEL found. Set it in backend/.env")

    client = OpenAI(
        api_key=settings.freellmapi_key,
        base_url=settings.freellmapi_base_url,
    )
    response = client.chat.completions.create(
        model=settings.freellmapi_model,
        messages=[
            {"role": "user", "content": "Reply with exactly these words: Travel agents online"}
        ],
    )
    reply = (response.choices[0].message.content or "").strip()
    print("  FreeLLMAPI says:", reply)
else:
    from google import genai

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
# Agent workflow

Generated from the real LangGraph graph by `backend/export_diagram.py`. Dotted lines are conditional routes decided at run time.

```mermaid
---
config:
  flowchart:
    curve: linear
---
graph TD;
	__start__([<p>__start__</p>]):::first
	orchestrator(orchestrator)
	destination_agent(destination_agent)
	weather_agent(weather_agent)
	select_destination(select_destination)
	places_lookup(places_lookup)
	transport_agent(transport_agent)
	accommodation_agent(accommodation_agent)
	itinerary_agent(itinerary_agent)
	budget_agent(budget_agent)
	critic_agent(critic_agent)
	finalize(finalize)
	__end__([<p>__end__</p>]):::last
	__start__ --> orchestrator;
	accommodation_agent --> itinerary_agent;
	budget_agent --> critic_agent;
	critic_agent -.-> accommodation_agent;
	critic_agent -.-> finalize;
	critic_agent -.-> itinerary_agent;
	critic_agent -.-> transport_agent;
	destination_agent -.-> finalize;
	destination_agent -.-> weather_agent;
	itinerary_agent --> budget_agent;
	orchestrator --> destination_agent;
	places_lookup --> accommodation_agent;
	places_lookup --> transport_agent;
	select_destination --> places_lookup;
	transport_agent --> itinerary_agent;
	weather_agent --> select_destination;
	finalize --> __end__;
	classDef default fill:#f2f0ff,line-height:1.2
	classDef first fill-opacity:0
	classDef last fill:#bfb6fc

```

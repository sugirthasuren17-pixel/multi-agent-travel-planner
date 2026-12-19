"""Writes the real workflow as a Mermaid diagram to ../docs/workflow.md (GitHub draws it automatically)."""
from pathlib import Path

from app.graph.workflow import trip_graph

mermaid = trip_graph.get_graph().draw_mermaid()
out = Path(__file__).resolve().parent.parent / "docs" / "workflow.md"
out.parent.mkdir(exist_ok=True)
out.write_text(
    "# Agent workflow\n\n"
    "Generated from the real LangGraph graph by `backend/export_diagram.py`. "
    "Dotted lines are conditional routes decided at run time.\n\n"
    f"```mermaid\n{mermaid}\n```\n",
    encoding="utf-8",
)
print(f"Wrote {out}")

"""A printable itinerary. Every price and duration is labelled as an estimate."""
from io import BytesIO
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

STATUS = {
    "approved": "Approved by the Travel Critic",
    "needs_attention": "Finished, but the Critic still has open problems",
    "failed": "No plan could be produced",
}
NOTE = ("Every price, duration and cost in this document is an AI estimate from general knowledge, not a verified live price. "
        "Hotel availability was not checked. Nothing has been booked.")


def _money(value: float, currency: str) -> str:
    return f"{value:,.0f} {currency}"


def blocks_for(state: dict) -> list[tuple[str, object]]:
    """The document as simple blocks: headings, paragraphs, tables and bullets. Testable without rendering."""
    req = state["request"]
    dest = state.get("selected_destination")
    budget = state.get("budget")
    cur = req.currency
    blocks: list[tuple[str, object]] = [
        ("h1", dest.name if dest else f"Trip from {req.origin}"),
        ("p", f"From {req.origin} to {dest.name if dest else 'a destination to be chosen'}. "
              f"{req.start_date:%d %b %Y} to {req.end_date:%d %b %Y} ({req.duration_days} days), {req.travellers} traveller(s)."),
        ("p", f"Plan status: {STATUS.get(state.get('final_status'), 'unknown')}."),
        ("note", NOTE),
    ]

    if budget:
        over = budget.over_budget
        blocks.append(("h2", "Budget (estimates)"))
        blocks.append(("table", [
            ["Item", "Estimate"],
            ["Transport", _money(budget.transport, cur)],
            ["Accommodation", _money(budget.accommodation, cur)],
            ["Food", _money(budget.food, cur)],
            ["Activities", _money(budget.activities, cur)],
            ["Local transport", _money(budget.local_transport, cur)],
            ["Safety margin (10%)", _money(budget.miscellaneous, cur)],
            ["Total estimated", _money(budget.total_estimated, cur)],
            ["Your budget", _money(budget.total_budget, cur)],
            ["Over budget by" if over else "Remaining", _money(abs(budget.remaining), cur)],
        ]))

    transports = state.get("transport_options", [])
    stays = state.get("stay_options", [])
    if transports or stays:
        blocks.append(("h2", "Options considered"))
        if transports:
            rows = [["Transport", "Journey", "Round trip, per person"]]
            for i, o in enumerate(transports):
                chosen = budget and i == budget.selected_transport_index
                rows.append([f"{o.mode}{' (chosen)' if chosen else ''}", f"about {o.duration_hours:g} h",
                             _money(o.cost_per_person_round_trip, cur)])
            blocks.append(("table", rows))
        if stays:
            rows = [["Stay", "Area", "Per room, per night"]]
            for i, o in enumerate(stays):
                chosen = budget and i == budget.selected_stay_index
                rows.append([f"{o.stay_type}{' (chosen)' if chosen else ''}", o.area, _money(o.price_per_room_per_night, cur)])
            blocks.append(("table", rows))

    for day in state.get("itinerary", []):
        blocks.append(("h2", f"Day {day.day_number}: {day.theme}"))
        blocks.append(("p", f"{day.day_date:%a %d %b %Y}. {day.weather_note or 'Weather not available.'}"))
        rows = [["Time", "Activity", "Duration", "Cost per person", "Setting"]]
        for a in day.activities:
            rows.append([a.time_slot.capitalize(), a.title, f"{a.duration_hours:g} h",
                         _money(a.cost_per_person, cur) if a.cost_per_person > 0 else "Free",
                         "Indoor" if a.indoor else "Outdoor"])
        blocks.append(("table", rows))
        blocks.append(("p", f"Food about {_money(day.food_cost_per_person, cur)} per person. "
                            f"Local transport about {_money(day.local_transport_cost_total, cur)} for the group."))

    summary = state.get("summary", {})
    blocks.append(("h2", "Notes"))
    for line in summary.get("disclaimers", []):
        blocks.append(("bullet", line))
    critic = state.get("critic")
    if critic:
        blocks.append(("bullet", f"Travel Critic: {critic.summary}"))
    for issue in summary.get("open_issues", []):
        blocks.append(("bullet", f"Open issue: {issue}"))
    return blocks


def render_pdf(blocks: list[tuple[str, object]]) -> bytes:
    base = getSampleStyleSheet()
    styles = {
        "h1": ParagraphStyle("h1", parent=base["Title"], fontSize=22, leading=26, alignment=0, spaceAfter=6),
        "h2": ParagraphStyle("h2", parent=base["Heading2"], fontSize=13, spaceBefore=12, spaceAfter=4,
                             textColor=colors.HexColor("#8a5a00")),
        "p": ParagraphStyle("p", parent=base["BodyText"], fontSize=9.5, leading=13),
        "note": ParagraphStyle("note", parent=base["BodyText"], fontSize=9, leading=12,
                               textColor=colors.HexColor("#555555"), fontName="Helvetica-Oblique"),
    }
    styles["bullet"] = styles["p"]

    story: list = []
    for kind, value in blocks:
        if kind == "table":
            cells = [[Paragraph(escape(str(c)), styles["p"]) for c in row] for row in value]
            table = Table(cells, repeatRows=1, hAlign="LEFT")
            table.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#f3ead8")),
                ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#cccccc")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
            ]))
            story += [table, Spacer(1, 4)]
        elif kind == "bullet":
            story.append(Paragraph("- " + escape(str(value)), styles["p"]))
        else:
            story.append(Paragraph(escape(str(value)), styles[kind]))

    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm,
                            topMargin=16 * mm, bottomMargin=16 * mm,
                            title="Trip itinerary (estimates)", author="Wayfinder")
    doc.build(story)
    return buffer.getvalue()


def trip_pdf(state: dict) -> bytes:
    return render_pdf(blocks_for(state))

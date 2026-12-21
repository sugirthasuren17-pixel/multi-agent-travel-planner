from enum import Enum

from pydantic import BaseModel, Field


class Intent(str, Enum):
    ANSWER_QUESTION = "answer_question"
    EXPLAIN = "explain"
    COMPARE_DESTINATIONS = "compare_destinations"
    CHANGE_BUDGET = "change_budget"
    CHANGE_TRAVELLERS = "change_travellers"
    CHANGE_DATES = "change_dates"
    CHANGE_DESTINATION = "change_destination"
    REGENERATE_DAY = "regenerate_day"
    ADD_ACTIVITY = "add_activity"
    REMOVE_ACTIVITY = "remove_activity"
    CHANGE_STAY = "change_stay"
    CHANGE_TRANSPORT = "change_transport"
    UNDO = "undo"
    BOOKING_REQUEST = "booking_request"
    SMALL_TALK = "small_talk"
    UNCLEAR = "unclear"


class ChatIntent(BaseModel):
    """What Gemini returns for each message. The code, not the AI, then decides what is allowed."""

    intent: Intent
    answer: str | None = None  # for questions, small talk and clarifying questions
    topic: str | None = None  # for explain: destination, transport, stay, itinerary, budget, review or all
    new_budget: float | None = None
    new_travellers: int | None = None
    new_start_date: str | None = None  # YYYY-MM-DD
    new_end_date: str | None = None
    new_destination: str | None = None
    day_number: int | None = None
    instruction: str | None = None  # what to do on that day, or which activity to add
    activity_to_remove: str | None = None
    preference: str | None = None  # for stay or transport: cheaper, better, best_fit, or a name


class ChatReply(BaseModel):
    reply: str
    action: str
    changed: bool = False
    focus_day: int | None = None
    can_undo: bool = False


class ChatTurn(BaseModel):
    role: str  # user | assistant
    text: str
    action: str | None = None

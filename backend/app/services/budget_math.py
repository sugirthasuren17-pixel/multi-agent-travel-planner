"""Plain budget arithmetic shared by the Itinerary, Budget and Critic agents.
No AI involved, so the numbers are predictable and testable."""
import math

from app.schemas.trip import StayOption, TransportOption, TripRequest

MISC_RATE = 0.10  # contingency added on top of all other costs


def nights(req: TripRequest) -> int:
    return max(req.duration_days - 1, 0)


def rooms(req: TripRequest) -> int:
    return math.ceil(req.travellers / 2)


def transport_cost(req: TripRequest, option: TransportOption | None) -> float:
    return option.cost_per_person_round_trip * req.travellers if option else 0.0


def stay_cost(req: TripRequest, option: StayOption | None) -> float:
    return option.price_per_room_per_night * nights(req) * rooms(req) if option else 0.0


def flexible_allowance(req: TripRequest, transports: list[TransportOption], stays: list[StayOption]) -> float:
    """How much food + activities + local transport can cost while the trip stays inside the budget."""
    pool = req.budget / (1 + MISC_RATE)
    first_t = transports[0] if transports else None
    first_s = stays[0] if stays else None
    allowance = pool - transport_cost(req, first_t) - stay_cost(req, first_s)

    # If the preferred options leave almost nothing, assume the budget agent will pick cheaper ones.
    if allowance < 0.3 * pool:
        cheap_t = min(transports, key=lambda t: t.cost_per_person_round_trip, default=None)
        cheap_s = min(stays, key=lambda s: s.price_per_room_per_night, default=None)
        allowance = max(allowance, pool - transport_cost(req, cheap_t) - stay_cost(req, cheap_s))
    return max(allowance, 0.0)

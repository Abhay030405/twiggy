"""Wire objects. RootModel keeps domain failures and successes flat."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, RootModel


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Dish(Record):
    listing_flagged: bool = False
    listing_reasons: list[str] = Field(default_factory=list)
    id: str
    restaurant_id: str
    name: str
    restaurant: str
    cuisine: str
    veg_type: Literal["veg", "egg", "nonveg"]
    jain_friendly: bool
    allergens: list[str]
    spice_level: int = Field(ge=0, le=5)
    price: int = Field(gt=0)
    prep_minutes: int
    eta: int
    rating: float
    distance_km: float


class Hit(Dish):
    is_open: bool


class MenuDish(Dish):
    reasons: list[str]
    safe_for_you: bool


class Restaurant(Record):
    id: str
    name: str
    city: str
    cuisine: str
    description: str
    rating: float
    lat: float
    lng: float
    is_open: bool
    open_hours: str
    price_band: str | int
    listing_flagged: bool
    listing_text: str
    listing_reasons: list[str]
    distance_km: float
    travel: int


class Search(Record):
    dishes: list[Hit]
    restaurants: list[Restaurant]
    hidden: int
    hidden_by_profile: int
    count: int


class Menu(Restaurant):
    dishes: list[MenuDish]


class Usual(Record):
    dishes: list[Dish]


class Suggestions(Usual):
    reason: str


class Profile(Record):
    diet: Literal["veg", "nonveg", "eggetarian", "jain"]
    allergens: list[str]
    city: str
    budget: int
    assistant_limits: dict[str, int] | None = None
    cap: int | None = None
    max_eta: int | None = None
    min_spice: int | None = None
    request_diet: str | None = None


class Line(Dish):
    quantity: int = Field(ge=1, le=20)


class Breakdown(Record):
    prep: int
    travel: int
    distance_km: float


class Kitchen(Record):
    restaurant_id: str
    restaurant: str
    total: int
    eta: int
    prep: int
    travel: int
    distance_km: float


class Cart(Record):
    lines: list[Line]
    total: int
    version: int
    eta: int
    eta_breakdown: Breakdown
    over_budget: bool
    deliver_to: str
    # One entry per delivery. More than one only if the user asked for it.
    kitchens: list[Kitchen] = Field(default_factory=list)


class Quote(Cart):
    confirmation_id: str
    expires_at: float
    requires_high_value_ack: bool


class Timeline(Record):
    PLACED: float
    ACCEPTED: float
    PREPARING: float
    OUT_FOR_DELIVERY: float
    DELIVERED: float


class Share(Record):
    name: str
    subtotal: int


class Sibling(Record):
    order_id: str
    restaurant: str
    total: int
    eta: int


class Order(Cart):
    # A group order has no single budget to compare with.
    over_budget: bool = False
    order_id: str
    status: Literal[
        "PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED", "CANCELLED"
    ]
    timeline: Timeline
    # Simulated. No payment gateway is connected.
    payment: Literal["PAID", "REFUNDED"] = "PAID"
    cancelled: bool = False
    reason: str = ""
    # Who owes what. Empty unless friends ordered together.
    shares: list[Share] = Field(default_factory=list)
    # Orders placed by the same approval at other kitchens.
    also: list[Sibling] = Field(default_factory=list)


class Member(Record):
    name: str
    you: bool
    host: bool
    lines: list[Line]
    subtotal: int
    blocked: list[str]


class Group(Record):
    id: str
    join_code: str
    city: str
    restaurant: str | None
    status: Literal["open", "locked", "ordered"]
    version: int
    expires_at: float
    members: list[Member]
    total: int
    eta: int
    eta_breakdown: Breakdown
    is_host: bool
    deliver_to: str | None = None
    quote: None
    order: None


class Eater(BaseModel):
    """Someone sharing the meal."""

    name: str = Field(default="", max_length=40)
    diet: Literal["nonveg", "veg", "jain", "eggetarian"] = "nonveg"
    allergens: list[str] = Field(default_factory=list, max_length=20)


class Item(BaseModel):
    dish_id: str
    quantity: int = Field(default=1, ge=1, le=20)


class PlanItem(Record):
    dish: Dish
    quantity: int = Field(ge=1, le=20)
    people: list[str]


class Plan(Record):
    restaurant: str
    restaurant_id: str
    items: list[PlanItem]
    total: int
    per_person: int
    eta: int
    # Dishes whose kitchen lists no allergens, when somebody has one.
    unlisted: list[str]


RECOVERY = {
    "SCOPE_REQUIRED": (
        "This token does not permit this action.",
        "Ask the owner to act in Twiggy.",
    ),
    "LIMIT_REACHED": ("An assistant limit was reached.", "Review limits in Account."),
    "NO_PLAN": (
        "No single kitchen fits this meal.",
        "Ask about a higher budget or a longer ETA.",
    ),
    "UNKNOWN_ALLERGEN": ("An exclusion was unclear.", "Ask which ingredient to avoid."),
    "NOT_FOUND": (
        "This item is unavailable to you.",
        "Check the ID using search, view_cart or your order history.",
    ),
    "CART_CHANGED": (
        "The bag changed.",
        "Call view_cart and preview_order again. Show the revised total.",
    ),
    "INVALID_QUANTITY": (
        "A line needs 1 to 20 portions.",
        "Reduce the quantity or use zero to remove a line.",
    ),
    "DIFFERENT_RESTAURANT": (
        "This dish comes from another kitchen.",
        "Ask before adding a separate delivery or replacing the bag.",
    ),
    "TOO_MANY_KITCHENS": (
        "A bag can hold up to three kitchens.",
        "Choose an existing kitchen.",
    ),
    "OVER_LIMIT": (
        "The bag exceeds the active spending cap.",
        "Reduce quantities or choose a cheaper dish.",
    ),
    "BLOCKED": (
        "The dish or bag conflicts with policy.",
        "Check get_profile and choose from eligible alternatives.",
    ),
    "EMPTY_CART": ("The bag is empty.", "Use add_to_cart before preview_order."),
    "PREVIEW_EXPIRED": (
        "Previews expire after five minutes.",
        "Call preview_order again and ask for fresh consent.",
    ),
    "CONFIRM_AGAIN": (
        "This total needs another approval.",
        "Repeat the total and wait for a second yes.",
    ),
    "SIGN_IN_REQUIRED": ("A member account is required.", "Sign in on Twiggy."),
    "ADDRESS_REQUIRED": (
        "Delivery needs an address.",
        "Save a delivery pin on Twiggy.",
    ),
    "PREFERENCES_REQUIRED": (
        "Diet and allergies need confirmation.",
        "Review preferences on Twiggy.",
    ),
    "TOO_LATE": ("Preparation already started.", "Use track_order for progress."),
    "ALREADY_IN_GROUP": (
        "You already belong to a group.",
        "Open the current group in Twiggy.",
    ),
}


class Failure(Record):
    message: str
    next_step: str


def explain(value):
    if isinstance(value, dict) and (code := value.get("code")):
        message, step = RECOVERY[code]
        if reasons := value.get("reasons"):
            message += " Conflicts include " + ", ".join(reasons) + "."
        return {"message": message, "next_step": step, **value}
    return value


class PlanError(Failure):
    code: Literal["NO_PLAN", "UNKNOWN_ALLERGEN"]
    # What the cheapest suitable kitchen would cost, if money was the only problem.
    cheapest: int | None = None


class Comparison(Record):
    dish: Dish
    others: list[Dish]
    compared: int
    saving: int


class Spending(Record):
    month: str
    total: int
    orders: int
    average: int
    budget: int
    over_budget: int
    top_dish: str | None


class Missing(Failure):
    code: Literal["NOT_FOUND"]


class CartError(Failure):
    code: Literal[
        "CART_CHANGED",
        "NOT_FOUND",
        "INVALID_QUANTITY",
        "DIFFERENT_RESTAURANT",
        "TOO_MANY_KITCHENS",
        "OVER_LIMIT",
        "BLOCKED",
    ]
    reasons: list[str] = Field(default_factory=list)
    alternatives: list[Dish] = Field(default_factory=list)


class ReviewError(Failure):
    code: Literal["CART_CHANGED", "EMPTY_CART", "BLOCKED"]


# The person finishes these in the web app. No tool can.
Setup = Literal["SIGN_IN_REQUIRED", "ADDRESS_REQUIRED", "PREFERENCES_REQUIRED"]


class PlacementError(Failure):
    code: (
        Literal[
            "CART_CHANGED", "EMPTY_CART", "BLOCKED", "PREVIEW_EXPIRED", "CONFIRM_AGAIN"
        ]
        | Setup
    )


class CancelError(Failure):
    code: Literal["NOT_FOUND", "TOO_LATE"]


class GroupError(Failure):
    code: Literal["ALREADY_IN_GROUP"] | Setup


class LimitError(Failure):
    code: Literal["LIMIT_REACHED", "SCOPE_REQUIRED"]


class Result(RootModel):
    model_config = ConfigDict(json_schema_extra={"type": "object"})


class MenuResult(Result):
    root: Menu | Missing


class PlanResult(Result):
    root: Plan | PlanError


class ComparisonResult(Result):
    root: Comparison | Missing


class EditResult(Result):
    root: Cart | CartError | LimitError


class PreviewResult(Result):
    root: Quote | ReviewError | LimitError


class PlacementResult(Result):
    root: Order | PlacementError | LimitError


class TrackResult(Result):
    root: Order | Missing


class CancelResult(Result):
    root: Order | CancelError | LimitError


class GroupResult(Result):
    root: Group | GroupError | LimitError

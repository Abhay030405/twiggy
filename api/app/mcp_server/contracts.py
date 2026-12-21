"""Wire objects. RootModel keeps domain failures and successes flat."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, RootModel


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Dish(Record):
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


class PlanError(Record):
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


class Missing(Record):
    code: Literal["NOT_FOUND"]


class CartError(Record):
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


class ReviewError(Record):
    code: Literal["CART_CHANGED", "EMPTY_CART", "BLOCKED"]


# The person finishes these in the web app. No tool can.
Setup = Literal["SIGN_IN_REQUIRED", "ADDRESS_REQUIRED", "PREFERENCES_REQUIRED"]


class PlacementError(Record):
    code: (
        Literal[
            "CART_CHANGED", "EMPTY_CART", "BLOCKED", "PREVIEW_EXPIRED", "CONFIRM_AGAIN"
        ]
        | Setup
    )


class CancelError(Record):
    code: Literal["NOT_FOUND", "TOO_LATE"]


class GroupError(Record):
    code: Literal["ALREADY_IN_GROUP"] | Setup


class Result(RootModel):
    model_config = ConfigDict(json_schema_extra={"type": "object"})


class MenuResult(Result):
    root: Menu | Missing


class PlanResult(Result):
    root: Plan | PlanError


class ComparisonResult(Result):
    root: Comparison | Missing


class EditResult(Result):
    root: Cart | CartError


class PreviewResult(Result):
    root: Quote | ReviewError


class PlacementResult(Result):
    root: Order | PlacementError


class TrackResult(Result):
    root: Order | Missing


class CancelResult(Result):
    root: Order | CancelError


class GroupResult(Result):
    root: Group | GroupError

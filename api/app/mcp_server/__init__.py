import os
from contextvars import ContextVar
from functools import wraps
from types import SimpleNamespace
from typing import Annotated, Literal, get_type_hints

from mcp.server import MCPServer
from mcp.server.transport_security import TransportSecuritySettings
from pydantic import Field

from ..cart import run
from ..db import transact
from . import contracts as out

actor = ContextVar("actor")
# Set only by the internal ASGI caller. External headers cannot create this scope.
delegation = ContextVar("delegation", default=None)
server = MCPServer("Twiggy Genie")
tools = {}


def tool(fn):
    tools[fn.__name__] = fn
    # REST retains its existing sparse payload. Give both SDK representations
    # the same validated defaults, including optional fields on domain errors.
    output = get_type_hints(fn)["return"]

    @wraps(fn)
    def wire(**kwargs):
        return output.model_validate(fn(**kwargs)).model_dump(mode="json")

    server.tool()(wire)
    return fn


def execute(name, args):
    scope = delegation.get()
    write = name not in {
        "search_restaurants",
        "get_profile",
        "view_cart",
        "get_menu",
        "track_order",
        "get_usual",
    }

    def command(s):
        if scope and write:
            if scope["readonly"]:
                return {"code": "BLOCKED"}
            if name == "place_order":
                quote = s["quote"]
                if args["confirmation_id"] != scope["approved"] or (
                    quote
                    and quote["requires_high_value_ack"]
                    and not quote.get("first_yes")
                ):
                    return {"code": "CONFIRM_AGAIN"}
            elif scope["version"] is not None and scope["version"] != s["version"]:
                return {"code": "CART_CHANGED"}
        return run(s, name, SimpleNamespace(**args))

    result = transact(
        actor.get(),
        command,
        write,
        lease=scope["lease"] if scope else None,
        effect=name,
    )

    if "order_id" in result:
        return {k: v for k, v in result.items() if k in out.Order.model_fields}
    return result


@tool
def replace_cart_item(
    source_dish_id: str, replacement_dish_id: str, expected_version: int
) -> out.EditResult:
    """Atomically replace an existing line, retaining its quantity and restaurant."""
    return execute("replace_cart_item", locals())


@tool
def search_restaurants(
    query: str = "",
    city: str = "",
    cuisine: str = "",
    diet: Literal["nonveg", "veg", "jain", "eggetarian"] = "nonveg",
    max_price: int = 999999,
    min_rating: float = 0,
    min_dish_rating: float = 0,
    max_eta_minutes: int = 999,
    spice_min: int = 0,
    spice_max: int = 5,
    open_only: bool = True,
    sort_by: Literal["rating", "price", "eta"] = "rating",
    limit: Annotated[int, Field(ge=1, le=50)] = 12,
) -> out.Search:
    """Find eligible open venues and dishes in your city. Select by dish ID."""
    return execute("search_restaurants", locals())


@tool
def get_menu(restaurant_id: str) -> out.MenuResult:
    """Inspect the menu and reasons a dish may be unavailable."""
    return execute("get_menu", locals())


@tool
def get_suggestions() -> out.Suggestions:
    """Rank eligible dishes for the current meal slot and optional weather."""
    from ..catalog.suggest import suggestions

    return suggestions(execute("get_profile", {}))


@tool
def get_usual() -> out.Usual:
    """Find recent, frequently ordered dishes still eligible under the current profile."""
    return execute("get_usual", locals())


@tool
def get_profile() -> out.Profile:
    """View dietary and delivery constraints."""
    return execute("get_profile", locals())


@tool
def add_to_cart(
    dish_id: str, quantity: Annotated[int, Field(ge=1, le=20)] = 1
) -> out.EditResult:
    """Increment a dish quantity. Check the cart before retrying."""
    return execute("add_to_cart", locals())


@tool
def update_cart_item(
    dish_id: str, quantity: Annotated[int, Field(ge=0, le=20)]
) -> out.EditResult:
    """Set an existing line quantity. Zero removes it."""
    return execute("update_cart_item", locals())


@tool
def clear_cart() -> out.EditResult:
    """Remove all dishes after asking the user."""
    return execute("clear_cart", locals())


@tool
def view_cart() -> out.Cart:
    """Read current lines, delivery estimate and total."""
    return execute("view_cart", locals())


@tool
def preview_order() -> out.PreviewResult:
    """Show the quote to the user. Ask for explicit consent, twice above ₹2,000."""
    return execute("preview_order", locals())


@tool
def place_order(
    confirmation_id: str, acknowledge_high_value: bool = False
) -> out.PlacementResult:
    """Place only after consent to this exact quote. Acknowledge only after a second yes above ₹2,000."""
    return execute("place_order", locals())


@tool
def track_order(order_id: str = "") -> out.TrackResult:
    """Track an order or the latest one if omitted."""
    return execute("track_order", locals())


@tool
def cancel_order(order_id: str, reason: str = "") -> out.CancelResult:
    """Cancel an explicitly requested order before preparation begins."""
    return execute("cancel_order", locals())


@tool
def create_group_order(
    name: Annotated[str, Field(min_length=1, max_length=40)] = "Host",
) -> out.GroupResult:
    """Start a two-hour shared order and return its join code. The host checks out on the web."""
    from ..groups import create

    return create(actor.get(), name)


hosts = [
    "127.0.0.1:*",
    "localhost:*",
    "testserver",
    "twiggy.internal",
    os.getenv("PUBLIC_HOST", "localhost"),
]
http = server.streamable_http_app(
    stateless_http=True,
    json_response=True,
    transport_security=TransportSecuritySettings(
        allowed_hosts=hosts,
        allowed_origins=["https://" + h for h in hosts]
        + ["http://localhost:*", "http://127.0.0.1:*"],
    ),
)

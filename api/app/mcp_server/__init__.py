import os
from contextvars import ContextVar
from types import SimpleNamespace
from typing import Annotated, Literal

from mcp.server import MCPServer
from mcp.server.transport_security import TransportSecuritySettings
from pydantic import Field

from ..cart import run
from ..db import transact

actor = ContextVar("actor")
server = MCPServer("Twiggy Genie")
tools = {}


def tool(fn):
    tools[fn.__name__] = fn
    return server.tool()(fn)


def execute(name, args):
    return transact(
        actor.get(),
        lambda s: run(s, name, SimpleNamespace(**args)),
        name
        not in {
            "search_restaurants",
            "get_profile",
            "view_cart",
            "get_menu",
            "track_order",
        },
    )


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
) -> dict:
    """Find eligible open venues and dishes in your city. Select by dish ID."""
    return execute("search_restaurants", locals())


@tool
def get_menu(restaurant_id: str) -> dict:
    """Inspect the menu and reasons a dish may be unavailable."""
    return execute("get_menu", locals())


@tool
def get_suggestions() -> dict:
    """Rank eligible dishes for the current meal slot and optional weather."""
    from ..catalog.suggest import suggestions

    return suggestions(execute("get_profile", {}))


@tool
def get_usual() -> dict:
    """Find recent, frequently ordered dishes still eligible under the current profile."""
    return execute("get_usual", locals())


@tool
def get_profile() -> dict:
    """View dietary and delivery constraints."""
    return execute("get_profile", locals())


@tool
def add_to_cart(dish_id: str, quantity: Annotated[int, Field(ge=1, le=20)] = 1) -> dict:
    """Increment a dish quantity. Check the cart before retrying."""
    return execute("add_to_cart", locals())


@tool
def update_cart_item(
    dish_id: str, quantity: Annotated[int, Field(ge=0, le=20)]
) -> dict:
    """Set an existing line quantity. Zero removes it."""
    return execute("update_cart_item", locals())


@tool
def clear_cart() -> dict:
    """Remove all dishes after asking the user."""
    return execute("clear_cart", locals())


@tool
def view_cart() -> dict:
    """Read current lines, delivery estimate and total."""
    return execute("view_cart", locals())


@tool
def preview_order() -> dict:
    """Show the quote to the user. Ask for explicit consent, twice above ₹2,000."""
    return execute("preview_order", locals())


@tool
def place_order(confirmation_id: str, acknowledge_high_value: bool = False) -> dict:
    """Place only after consent to this exact quote. Acknowledge only after a second yes above ₹2,000."""
    return execute("place_order", locals())


@tool
def track_order(order_id: str = "") -> dict:
    """Track an order or the latest one if omitted."""
    return execute("track_order", locals())


@tool
def cancel_order(order_id: str, reason: str = "") -> dict:
    """Cancel an explicitly requested order before preparation begins."""
    return execute("cancel_order", locals())


@tool
def create_group_order(
    name: Annotated[str, Field(min_length=1, max_length=40)] = "Host",
) -> dict:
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

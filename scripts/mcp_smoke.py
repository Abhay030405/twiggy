"""Exercise a running simulator using the official MCP client."""

import asyncio
import json
import sys

import httpx2
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client


async def probe(url):
    async with httpx2.AsyncClient() as client:
        result = await client.post(
            url + "/api/eval/token", json={"diet": "veg", "city": "Bengaluru"}
        )
        result.raise_for_status()
        client.headers["Authorization"] = "Bearer " + result.json()["token"]
        async with (
            streamable_http_client(url + "/mcp", http_client=client) as streams,
            ClientSession(*streams) as session,
        ):
            await session.initialize()
            prompts = await session.list_prompts()
            assert "order_food" in {p.name for p in prompts.prompts}
            assert (
                await session.get_prompt("order_food", arguments={"request": "dosa"})
            ).messages
            resources = await session.list_resources()
            assert {"twiggy://profile", "twiggy://policy"} <= {
                str(r.uri) for r in resources.resources
            }
            saved = await session.read_resource("twiggy://profile")
            assert json.loads(saved.contents[0].text)["diet"] == "veg"
            print([t.name for t in (await session.list_tools()).tools])

            async def call(name, **args):
                result = await session.call_tool(name, args)
                if result.is_error:
                    raise ValueError(name)
                return json.loads(result.content[0].text)

            result = await call("search_restaurants", query="dosa")
            dish = result["dishes"][0]
            await call("get_menu", restaurant_id=dish["restaurant_id"])
            await call("add_to_cart", dish_id=dish["id"])
            assert (await call("view_cart"))["total"] == dish["price"]
            quote = await call("preview_order")
            assert quote["total"] == dish["price"] <= 2000
            # This is an isolated synthetic account on the order simulator.
            order = await call("place_order", confirmation_id=quote["confirmation_id"])
            oid = order["order_id"]
            assert (await call("track_order", order_id=oid))["order_id"] == oid
            assert (await call("cancel_order", order_id=oid, reason="Smoke test"))[
                "status"
            ] == "CANCELLED"
            print("Simulated checkout and cancellation passed")


if __name__ == "__main__":
    asyncio.run(probe(sys.argv[1].rstrip("/")))

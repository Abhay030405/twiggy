const { chromium } = require("playwright");
const assert = require("node:assert/strict");
const { member } = require("./member.cjs");
const url = process.env.BASE_URL || "http://127.0.0.1:8080";
(async () => {
  const browser = await chromium.launch();
  const context = await browser.newContext({ viewport: { width: 1366, height: 900 } });
  const p = await context.newPage();
  const errors = [];
  p.on("pageerror", (e) => errors.push(e.message));
  p.setDefaultTimeout(12000);
  const headers = { "X-Twiggy": "web" };
  const shot = async (name) => {
    if (process.env.SHOTS) {
      await p.waitForTimeout(1800);
      await p.screenshot({ path: `${process.env.SHOTS}/${name}.png` });
    }
  };
  const button = (name) => p.getByRole("button", { name }).first();
  const post = async (path, data) =>
    (await context.request.post(`${url}/api/${path}`, { headers, data })).json();
  const get = async (path) =>
    (await context.request.get(`${url}/api/${path}`, { headers })).json();
  try {
    await member(context.request, url);
    await p.goto(url + "/order/");
    await p.locator(".food,.menu li").first().waitFor();
    const { dishes } = await post("tools/search_restaurants", { limit: 50 });
    const a = dishes[0];
    const b = dishes.find((d) => d.restaurant_id !== a.restaurant_id);
    await post("tools/add_to_cart", { dish_id: a.id });
    await p.goto(`${url}/order/#/kitchen/${b.restaurant_id}`);
    await p.reload();
    await button(`Add ${b.name} to bag`).click();
    await button("Order from both").waitFor();
    await shot("k1-ask");
    await button("Order from both").click();
    await p.getByLabel("From " + a.restaurant).waitFor();
    await p.getByLabel("From " + b.restaurant).waitFor();
    await shot("k2-bag");
    await p.getByLabel("Your bag").getByRole("button", { name: "Review order" }).click();
    await button(/^Place order/).waitFor();
    await shot("k3-checkout");
    await p.locator("button:enabled", { hasText: "Place order" }).click();

    // Both deliveries share a map, and each has its own page and status.
    await p.getByLabel("Delivery map").waitFor();
    await p.locator(".mapPin.rider").nth(1).waitFor();
    assert.equal(await p.locator(".mapPin.shop").count(), 2);
    assert.equal(await p.locator(".mapPin.home").count(), 1);
    assert.equal((await get("orders")).orders.length, 2);
    await p.getByText("Paid (simulated)").waitFor();
    if (process.env.SHOTS) await p.locator(".mapBox[data-ready]").waitFor();
    await shot("k4-track");
    const tabs = p.getByLabel("Your deliveries").getByRole("button");
    assert.equal(await tabs.count(), 2);
    await tabs.nth(1).click();
    await button("Cancel order").click();
    await button("Yes, cancel it").click();
    await p.getByText("Refunded (simulated)").waitFor();
    await p.waitForFunction(
      () => document.querySelectorAll(".mapPin.rider").length === 1,
    );
    await tabs.nth(0).click();
    await p.getByText("Paid (simulated)").waitFor();

    await p.setViewportSize({ width: 375, height: 812 });
    await p.reload();
    await p.locator(".mapPin.rider").waitFor();
    assert.equal(
      await p.evaluate(() => document.documentElement.scrollWidth),
      375,
    );
    if (process.env.SHOTS) await p.locator(".mapBox[data-ready]").waitFor();
    await shot("k5-phone");

    // The map is in the chat too.
    await p.setViewportSize({ width: 1366, height: 900 });
    await p.goto(url + "/order/#/genie");
    const send = async (text) => {
      await p.getByLabel("Message Genie").fill(text);
      await button(/^Send$/).click();
    };
    await send("order kadai paneer");
    await button(/^Confirm ₹/).waitFor();
    await send("order masala dosa");
    await p.locator(".gchat").getByRole("button", { name: "Order from both" }).click();
    await p.getByText(/from 2 kitchens/).waitFor();
    await button(/^Confirm ₹/).click();
    await p.getByLabel("Delivery map").waitFor();
    await p.locator(".mapPin.rider").nth(1).waitFor();
    assert.equal(await p.locator(".chatTimeline").count(), 2);
    await shot("k6-chat");

    // Each delivery opens its own page.
    const second = p.locator(".chatTimeline").nth(0);
    const name = (await second.locator("b").first().innerText()).split(" · ")[0];
    await second.getByRole("button", { name: /View order/ }).click();
    await p
      .getByLabel("Your deliveries")
      .getByRole("button", { name, pressed: true })
      .waitFor();

    // Halfway through the trip, the rider is halfway along the line.
    const { order } = await get("state");
    const route = await get(`orders/${order.order_id}/map`);
    const at = (part) =>
      p.clock.setFixedTime(
        new Date(1000 * (route.leaves + part * (route.arrives - route.leaves))),
      );
    const row = p
      .getByLabel("Delivery map")
      .locator("li", { hasText: route.restaurant });
    await at(0.5);
    await row
      .getByText(`Rider about ${(route.distance_km / 2).toFixed(1)} km away`)
      .waitFor();
    const spot = () =>
      p.getByTitle("Rider from " + route.restaurant).boundingBox();
    const home = await p.getByTitle("Your address").boundingBox();
    const gap = (b) => Math.hypot(b.x - home.x, b.y - home.y);
    await p.waitForTimeout(1500);
    const half = gap(await spot());
    await shot("k7-moving");
    await at(0.9);
    await p.waitForTimeout(2500);
    assert(gap(await spot()) < half / 2, "The rider should be nearer");
    await at(1.1);
    await row.getByText("Delivered").waitFor();
    assert.deepEqual(errors, []);
    console.log("Kitchens passed: two kitchens, one confirmation, map, moving rider, one cancelled, chat, 375px.");
  } catch (e) {
    await shot("k-error");
    console.log(errors, (await p.locator("body").innerText()).slice(-900));
    throw e;
  } finally {
    await browser.close();
  }
})();

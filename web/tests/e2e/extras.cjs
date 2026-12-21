const { chromium } = require("playwright");
const assert = require("node:assert/strict");
const { member } = require("./member.cjs");
const url = process.env.BASE_URL || "http://127.0.0.1:8080";
(async () => {
  const browser = await chromium.launch();
  const context = await browser.newContext({ viewport: { width: 1366, height: 850 } });
  const p = await context.newPage();
  const errors = [];
  p.on("pageerror", (e) => errors.push(e.message));
  p.setDefaultTimeout(12000);
  const shot = async (name) => {
    if (process.env.SHOTS) {
      await p.waitForTimeout(700);
      await p.screenshot({ path: process.env.SHOTS + "/" + name + ".png" });
    }
  };
  const button = (name) => p.getByRole("button", { name }).first();
  const inView = (name) =>
    button(name).evaluate((e) => {
      const { top, bottom } = e.getBoundingClientRect();
      return top >= 0 && bottom <= innerHeight;
    });
  const post = async (path, data) =>
    (
      await context.request.post(url + "/api/" + path, {
        headers: { "X-Twiggy": "web" },
        data,
      })
    ).json();
  const state = async () =>
    (
      await context.request.get(url + "/api/state", {
        headers: { "X-Twiggy": "web" },
      })
    ).json();
  const send = async (text) => {
    await p.getByLabel("Message Genie").fill(text);
    await button(/^Send$/).click();
  };
  try {
    // One meal for people with different diets.
    await member(context.request, url);
    await p.goto(url + "/order/#/genie");
    await button(/Plan one meal for everyone/).click();
    await shot("x1-start");
    await button(/^Send$/).click();
    const plan = p.getByLabel("Meal plan");
    await plan.waitFor();
    await plan.getByText(/Jain guest 1/).waitFor();
    assert.equal((await state()).cart.lines.length, 0);
    // The way to accept is visible without scrolling, on a laptop.
    assert(await inView("Add this meal"));
    await shot("x2-plan");
    await button("Add this meal").click();
    await button(/^Confirm ₹/).waitFor();
    let now = await state();
    assert.equal(now.cart.lines.reduce((n, d) => n + d.quantity, 0), 5);
    assert(now.cart.total < 1500 && now.order === null);
    await shot("x3-review");

    // A second plan asks before it replaces the bag.
    await send("dinner for 3, all veg");
    await plan.waitFor();
    await button("Add this meal").click();
    await button("Replace my bag").waitFor();
    assert.equal((await state()).cart.version, now.cart.version);
    await button("Replace my bag").click();
    await button(/^Confirm ₹/).waitFor();
    now = await state();
    assert.equal(now.cart.lines.reduce((n, d) => n + d.quantity, 0), 3);
    await button(/^Confirm ₹/).click();
    await p.locator(".chatTimeline").waitFor();

    // Spending, in the chat and on the orders page.
    await send("how much have I spent this month?");
    await p.getByText(/^You’ve spent ₹/).last().waitFor();
    await p.goto(url + "/order/#/orders");
    await p.getByLabel("Spending this month").waitFor();
    await shot("x4-orders");

    // A dish that costs less at another kitchen says so.
    const menu = (await post("tools/search_restaurants", { limit: 50 })).dishes;
    let dear;
    for (const d of menu) {
      const found = await post("tools/compare_prices", { dish_id: d.id });
      if (found.saving) {
        dear = d;
        break;
      }
    }
    await p.goto(url + "/order/#/kitchen/" + dear.restaurant_id);
    await p.getByRole("button", { name: dear.name }).first().click();
    const deal = p.locator(".deal");
    await deal.waitFor();
    await shot("x5-deal");
    await deal.click();
    await p.waitForFunction(
      (name) => !document.querySelector(".dish")?.textContent.includes(name),
      dear.restaurant + ",",
    );

    await p.setViewportSize({ width: 375, height: 812 });
    await p.goto(url + "/order/#/genie");
    await p.reload();
    await p.getByLabel("Message Genie").waitFor();
    await send("Dinner for 5 under ₹1500, 2 veg, 1 jain, no peanuts");
    await plan.waitFor();
    assert(await p.evaluate(() => document.body.scrollWidth <= innerWidth));
    await p.waitForFunction(() => scrollY < 5);
    await shot("x6-phone");
    assert.deepEqual(errors, []);
    console.log("Extras passed: meal plan, bag replacement, spending, price comparison, 375px.");
  } catch (e) {
    await shot("x-error");
    console.log(errors, (await p.locator("body").innerText()).slice(-900));
    throw e;
  } finally {
    await browser.close();
  }
})();

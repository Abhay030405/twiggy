// One person orders through Browse and Genie, against the real API.
const { chromium } = require("playwright");
const assert = require("node:assert/strict");
const { member } = require("./member.cjs");
const url = process.env.BASE_URL || "http://127.0.0.1:8080";

(async () => {
  const browser = await chromium.launch();
  try {
    const context = await browser.newContext({
      viewport: { width: 1280, height: 850 },
    });
    // Speech engines need a microphone, so the test supplies the words.
    await context.addInitScript(() => {
      window.SpeechRecognition = window.webkitSpeechRecognition = class {
        start() {
          const words = [[{ transcript: "kuch meetha" }]];
          setTimeout(() => this.onresult({ results: words }), 30);
        }
        stop() {
          this.onend();
        }
        abort() {}
      };
    });
    const p = await context.newPage();
    p.setDefaultTimeout(8000);
    const errors = [];
    p.on("pageerror", (e) => errors.push(e.message));
    const state = async () =>
      (await p.request.get(url + "/api/state", { headers: {} })).json();
    const button = (name, exact = false) =>
      p.getByRole("button", { name, exact });
    const bag = p.getByRole("dialog", { name: "Your bag" });

    // The landing page leads to both ways of ordering.
    await member(context.request, url);
    await p.goto(url);
    await p.getByRole("link", { name: "Browse food" }).click();
    await p.locator(".grid .food").first().waitFor();
    assert(p.url().endsWith("/order/"));

    // Filters answer honestly and keep their place in Genie.
    await p.getByLabel("Search dishes and restaurants").fill("dosa");
    await button("Under ₹300").click();
    await p.getByRole("heading", { name: /^\d+ dish/ }).waitFor();
    await p.waitForFunction(() => {
      const prices = [...document.querySelectorAll(".grid strong")];
      return (
        prices.length &&
        prices.every((e) => +e.textContent.replace(/\D/g, "") < 300)
      );
    });
    await button("Genie", true).first().click();
    await p.getByText("Still with you from Browse: dosa, under ₹300").waitFor();

    // A suggestion explains itself and changes nothing until it is added.
    await p.getByLabel("Message Genie").fill("spicy veg under 300, no peanuts");
    await button("Send").click();
    await button("Add to bag").waitFor();
    assert.equal(await p.locator(".pick .asks li").count(), 4);
    assert.equal((await state()).cart.lines.length, 0);
    await button("Add to bag").click();
    await p.getByText("In your bag, not ordered yet").waitFor();
    await p.getByLabel("Message Genie").fill("make it two");
    await button("Send").click();
    await p.getByText("Done: 2 ×").waitFor();
    assert.equal((await state()).cart.lines[0].quantity, 2);
    await p.getByLabel("Message Genie").fill("no");
    await button("Send").click();
    await p.getByText("stopped checkout.", { exact: false }).waitFor();
    assert.equal((await state()).order, null);

    // Speech fills the message box and is never sent on its own.
    await button("Speak your request").click();
    await p.locator(".hear", { hasText: "kuch meetha" }).waitFor();
    await button("Stop listening").click();
    assert.equal(
      await p.getByLabel("Message Genie").inputValue(),
      "kuch meetha",
    );

    // Removing can be undone.
    await button(/^Open bag, /).click();
    await bag.getByRole("button", { name: /^Remove (?!one)/ }).click();
    await bag.getByText("Nothing in here yet.").waitFor();
    await bag.getByRole("button", { name: "Undo" }).click();
    await bag.getByRole("button", { name: "Review order" }).waitFor();
    assert.equal((await state()).cart.lines[0].quantity, 2);
    await p.keyboard.press("Escape");

    // Another kitchen's dish asks before replacing the bag.
    const [{ restaurant_id }] = (await state()).cart.lines;
    const other = restaurant_id === "R085" ? "R025" : "R085";
    await p.goto(`${url}/order/#/kitchen/${other}`);
    await p.reload();
    await p.locator(".menu .add").first().click();
    await button("Keep my bag").click();
    assert.equal((await state()).cart.lines[0].restaurant_id, restaurant_id);
    await p.locator(".menu .add").first().click();
    await button("Empty bag and add this").click();
    await bag.getByRole("button", { name: "Review order" }).click();
    await p.getByRole("heading", { name: "Check it over" }).waitFor();
    assert.equal((await state()).cart.lines[0].restaurant_id, other);

    // An assistant's edit arrives live, and the page prices it again.
    await button(/^Place order · /).waitFor();
    const made = await p.request.post(url + "/api/token", {
      headers: { "X-Twiggy": "web" },
      data: {},
    });
    const { token } = await made.json();
    const lines = (await state()).cart.lines;
    const quantity = Math.floor(2000 / lines[0].price) + 1;
    const answer = await p.request.post(url + "/mcp", {
      headers: {
        Authorization: "Bearer " + token,
        Accept: "application/json, text/event-stream",
      },
      data: {
        jsonrpc: "2.0",
        id: 1,
        method: "tools/call",
        params: {
          name: "update_cart_item",
          arguments: { dish_id: lines[0].id, quantity },
        },
      },
    });
    assert.equal(answer.status(), 200);
    const total = "₹" + (lines[0].price * quantity).toLocaleString("en-IN");

    // Above ₹2,000 one yes is not enough, and backing out orders nothing.
    await button("Place order · " + total).click();
    await button("No, let me change it").click();
    await button("Place order · " + total).click();
    await button("Yes, order for " + total).waitFor();
    assert.equal((await state()).order, null);
    await button("Yes, order for " + total).click();
    await p.getByRole("heading", { name: "It’s ordered" }).waitFor();
    assert.equal((await state()).cart.lines.length, 0);

    await button("Cancel order").click();
    await button("Yes, cancel it").click();
    const cancelled = p.getByRole("heading", {
      name: "Your order is cancelled",
    });
    await cancelled.waitFor();
    await p.reload();
    await cancelled.waitFor();
    assert.equal(await p.getByLabel("Delivery map").count(), 0);
    await button("Orders", true).first().click();
    await p.getByRole("heading", { name: "Past orders" }).waitFor();
    await p.getByText("Cancelled", { exact: true }).waitFor();

    // Every screen opens directly and fits a small phone.
    await p.setViewportSize({ width: 375, height: 760 });
    for (const screen of [
      "browse",
      "genie",
      "kitchen/R085",
      "checkout",
      "track",
      "group",
      "prefs",
      "orders",
      "account",
      "setup/address",
    ]) {
      await p.goto(`${url}/order/#/${screen}`);
      await p.reload();
      await p
        .locator("main:not([role]) h1")
        .first()
        .waitFor()
        .catch(e => {
          throw new Error(`${screen} never showed its heading: ${e.message.split("\n")[0]}`);
        });
      assert.equal(
        await p.evaluate(() => document.documentElement.scrollWidth),
        375,
        screen,
      );
    }

    // Losing the connection is stated, and it clears by itself.
    await context.setOffline(true);
    await p.getByText("You’re offline.").waitFor();
    await context.setOffline(false);
    await p.getByText("You’re offline.").waitFor({ state: "detached" });

    await p.goto(url + "/evals/");
    await p.getByRole("heading", { name: "Ordering checks" }).waitFor();
    assert.deepEqual(errors, []);
    console.log(
      "Order smoke passed: browse, Genie, voice, undo, one kitchen, live edit, second yes, cancel, 375px, offline.",
    );
  } finally {
    await browser.close();
  }
})();

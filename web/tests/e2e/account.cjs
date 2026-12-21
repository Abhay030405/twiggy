// A new visitor cannot order until they sign up, add an address and confirm their diet.
const { chromium } = require("playwright");
const assert = require("node:assert/strict");
const { randomBytes } = require("node:crypto");
const url = process.env.BASE_URL || "http://127.0.0.1:8080";
(async () => {
  const browser = await chromium.launch();
  const context = await browser.newContext({
    viewport: { width: 1366, height: 900 },
    permissions: ["geolocation"],
    geolocation: { latitude: 12.9784, longitude: 77.6408 },
  });
  const p = await context.newPage();
  const errors = [];
  p.on("pageerror", (e) => errors.push(e.message));
  p.setDefaultTimeout(12000);
  const shot = async (name) => {
    if (process.env.SHOTS) {
      await p.waitForTimeout(1500);
      await p.screenshot({ path: `${process.env.SHOTS}/${name}.png` });
    }
  };
  const button = (name, exact = false) =>
    p.getByRole("button", { name, exact }).first();
  const main = p.locator("main");
  const state = async () =>
    (await context.request.get(url + "/api/state")).json();
  const send = async (text) => {
    await p.getByLabel("Message Genie").fill(text);
    await button(/^Send$/).click();
  };
  const email = randomBytes(8).toString("hex") + "@example.org";
  const password = randomBytes(16).toString("hex");
  try {
    // Genie fills a guest's bag, but a yes orders nothing.
    await p.goto(url + "/order/#/genie");
    await send("order kadai paneer");
    await button(/^Confirm ₹/).click();
    await p.getByText(/Please sign in or create an account/).waitFor();
    await shot("a1-genie");
    let now = await state();
    assert.equal(now.order, null);
    const bag = now.cart.lines.map((d) => d.id);
    assert.equal(bag.length, 1);

    // Checkout offers the first step instead of an order button.
    await p.goto(url + "/order/#/checkout");
    await button("Sign in to order").waitFor();
    assert.equal(await p.getByRole("button", { name: /^Place order/ }).count(), 0);
    await shot("a2-checkout");
    await button("Sign in to order").click();
    await p.getByText("Step 1 of 3").waitFor();
    await shot("a3-signup");
    await p.getByLabel("Email").fill(email);
    await p.getByLabel("Password", { exact: true }).fill(password);
    await p.getByLabel("Your bag").getByText(/Kadai paneer/).waitFor();
    await button("Show password").click();
    assert.equal(
      await p.getByLabel("Password", { exact: true }).getAttribute("type"),
      "text",
    );
    await button("Create account").click();

    // An address needs a pin as well as text.
    await p.getByText("Step 2 of 3").waitFor();
    assert.equal(await p.getByText("You were signed out").count(), 0);
    await p.getByLabel("Flat, house or building").fill("Flat 4, Lake View");
    await p.getByLabel("Area or street").fill("Indiranagar");
    await p.getByLabel("PIN code").fill("560038");
    await p.locator(".pinBox .maplibregl-canvas").waitFor({ state: "attached" });
    await button("Save address").click();
    await p.getByRole("alert").filter({ hasText: "Move the map" }).waitFor();
    await button("Use my current location").click();
    await p
      .getByRole("alert")
      .filter({ hasText: "Move the map" })
      .waitFor({ state: "detached" });
    if (process.env.SHOTS)
      await p.locator(".mapBox[data-ready]").waitFor();
    await shot("a4-address");
    await button("Save address").click();

    // Defaults are not an answer, so nothing is chosen in advance.
    await p.getByText("Step 3 of 3").waitFor();
    assert.equal(await main.locator('[aria-pressed="true"]').count(), 0);
    assert(await button("Save and continue").isDisabled());
    await button("Vegetarian").click();
    assert(await button("Save and continue").isDisabled());
    await button("None of these").click();
    await shot("a5-food");
    await button("Save and continue").click();

    // Back at checkout with the same bag and the real address.
    await p.getByRole("heading", { name: "Check it over" }).waitFor();
    await p.getByText("Flat 4, Lake View, Indiranagar, Bengaluru 560038").waitFor();
    now = await state();
    assert.deepEqual(now.cart.lines.map((d) => d.id), bag);
    assert(Math.abs(now.address.lat - 12.9784) < 0.001);

    // An allergy added later flags what is already in the bag.
    const [allergen] = now.cart.lines[0].allergens;
    const web = { headers: { "X-Twiggy": "web" } };
    const patch = (allergens) =>
      context.request.patch(url + "/api/profile", {
        ...web,
        data: { allergens, confirmed: true },
      });
    await patch([allergen]);
    await p.getByText(/no longer fits your saved preferences/).waitFor();
    assert(await button(/^Place order/).isDisabled());
    await patch([]);
    await p.locator("button:enabled", { hasText: "Place order" }).click();
    await p.getByRole("heading", { name: "It’s ordered" }).waitFor();
    const { order } = await state();
    const map = await (
      await context.request.get(`${url}/api/orders/${order.order_id}/map`)
    ).json();
    assert(Math.abs(map.home[0] - 12.9784) < 0.001);
    await p.getByTitle("Your address").waitFor();
    await shot("a6-track");

    // The address can be changed later, starting from the saved pin.
    await p.goto(url + "/order/#/prefs");
    await button("Change address").click();
    assert.equal(await p.getByLabel("PIN code").inputValue(), "560038");
    await p.getByLabel("Flat, house or building").fill("Flat 9");
    await button("Save address").click();
    await p.getByText("Flat 9, Indiranagar, 560038").waitFor();
    await shot("a7-prefs");

    // Someone returning on another device keeps the bag they just filled.
    const other = await browser.newContext({ viewport: { width: 375, height: 812 } });
    const q = await other.newPage();
    q.on("pageerror", (e) => errors.push(e.message));
    q.setDefaultTimeout(12000);
    await q.goto(url + "/order/");
    await q.locator(".grid .food").first().waitFor();
    await other.request.post(url + "/api/tools/add_to_cart", {
      ...web,
      data: { dish_id: bag[0] },
    });
    await q.goto(url + "/order/#/checkout");
    await q.getByRole("button", { name: "Sign in to order" }).click();
    // A taken email says so and leads to signing in.
    await q.getByLabel("Email").fill(email);
    await q.getByLabel("Password", { exact: true }).fill(password);
    await q.getByRole("button", { name: "Create account" }).click();
    await q.getByText("An account already uses this email.").waitFor();
    await q.getByRole("button", { name: "Sign in instead" }).click();
    await q.getByLabel("Email").fill(email);
    await q.getByLabel("Password", { exact: true }).fill("wrong-password");
    await q.locator("form").getByRole("button", { name: "Sign in" }).click();
    await q.getByText(/email and password don’t match/).waitFor();
    await q.getByLabel("Password", { exact: true }).fill(password);
    await q.locator("form").getByRole("button", { name: "Sign in" }).click();
    await q.getByText(/^Flat 9, Indiranagar/).waitFor();
    assert.equal(
      await q.evaluate(() => document.documentElement.scrollWidth),
      375,
    );
    await q.goto(url + "/order/#/setup/address");
    await q.locator(".pinBox .maplibregl-canvas").waitFor({ state: "attached" });
    assert.equal(
      await q.evaluate(() => document.documentElement.scrollWidth),
      375,
    );
    // A browser without 3D graphics can still set an address by location.
    const plain = await q.context().newPage();
    await plain.addInitScript(() => {
      const real = HTMLCanvasElement.prototype.getContext;
      HTMLCanvasElement.prototype.getContext = function (kind, ...rest) {
        return kind.startsWith("webgl") ? null : real.call(this, kind, ...rest);
      };
    });
    await plain.goto(url + "/order/#/setup/address");
    await plain.getByText("The map can’t be shown in this browser.").waitFor();
    await plain.close();
    // A page left open during an update says to refresh, not a blank map.
    const old = await q.context().newPage();
    await old.goto(url + "/order/#/account");
    await old.getByRole("button", { name: "Sign out" }).waitFor();
    await old.route("**/_next/static/**", (r) => r.fulfill({ status: 404 }));
    await old.evaluate(() => (location.hash = "#/setup/address"));
    await old.getByText("Refresh the page to see it.").waitFor();
    await old.close();
    if (process.env.SHOTS)
      await q.screenshot({ path: process.env.SHOTS + "/a8-phone.png" });
    assert.deepEqual(errors, []);
    console.log(
      "Account passed: guest refused, sign up, address and pin, diet, same bag, map, changed address, sign in, 375px.",
    );
  } catch (e) {
    await shot("a-error");
    console.log(errors, (await p.locator("body").innerText()).slice(-900));
    throw e;
  } finally {
    await browser.close();
  }
})();

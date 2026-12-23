const { chromium } = require("playwright");
const assert = require("node:assert/strict");
const { randomUUID } = require("node:crypto");

(async () => {
  const browser = await chromium.launch();
  try {
    const origin = process.env.BASE_URL || "http://127.0.0.1:8080";
    const context = await browser.newContext({ baseURL: origin });
    await context.route("**/*", route =>
      new URL(route.request().url()).origin === origin ? route.continue() : route.abort()
    );
    const page = await context.newPage();
    page.setDefaultTimeout(10000);
    const request = async (path, data, method = "POST") => {
      const response = await context.request.fetch("/api/" + path, {
        data, method, headers: { "X-Twiggy": "web" },
      });
      assert(response.ok(), path);
      return response.json();
    };
    await request("signup", {
      credentials: { email: randomUUID() + "@example.org", password: randomUUID() },
      profile: {},
    });
    await request("address", {
      city: "Bengaluru", line: "Test flat", area: "Indiranagar",
      pincode: "560038", lat: 12.9784, lng: 77.6408,
    }, "PUT");
    await request("profile", { confirmed: true }, "PATCH");
    const { token } = await request("token", {});
    const rpc = async (method, params) => {
      const response = await context.request.post("/mcp", {
        headers: { Authorization: "Bearer " + token, Accept: "application/json, text/event-stream" },
        data: { jsonrpc: "2.0", id: 1, method, params },
      });
      return response.json();
    };
    const call = (name, args = {}) => rpc("tools/call", { name, arguments: args });
    for (const path of ["/", "/evals/", "/order/#/account"]) {
      assert.equal((await page.goto(path)).status(), 200);
    }
    await page.getByRole("button", { name: "Create token" }).waitFor();
    await page.getByLabel("Assistant name").fill("Offline reader");
    await page.getByRole("button", { name: "Create token" }).click();
    await page.getByText("Offline reader · read").waitFor();
    await page.getByRole("button", { name: "Revoke Offline reader" }).click();
    await page.getByText("Offline reader · read").waitFor({ state: "detached" });
    await page.getByLabel("Daily limit (₹)").fill("4500");
    const saved = page.waitForResponse(r => r.url().endsWith("/api/assistant/limits"));
    await page.getByRole("button", { name: "Save limits" }).click();
    assert.equal((await (await saved).json()).daily, 4500);
    await page.reload();
    assert.equal(await page.getByLabel("Daily limit (₹)").inputValue(), "4500");
    await rpc("initialize", {
      protocolVersion: "2025-11-25", clientInfo: { name: "test", version: "1" },
      capabilities: { elicitation: { url: {} } },
    });
    await call("add_to_cart", { dish_id: "D0001", quantity: 6 });
    const quote = (await call("preview_order")).result.structuredContent;
    assert(quote.total > 2000);
    const place = () => call("place_order", {
      confirmation_id: quote.confirmation_id, acknowledge_high_value: true,
    });
    assert.equal((await place()).error.code, -32042);
    const approved = page.waitForResponse(r => r.url().endsWith("/api/assistant/decision"));
    await page.getByRole("button", { name: "Approve ₹" + quote.total }).click();
    assert((await approved).ok());
    assert.equal((await place()).result.structuredContent.total, quote.total);
    await request("profile", { diet: "veg" }, "PATCH");
    const menu = (await call("get_menu", { restaurant_id: "R001" })).result.structuredContent;
    const blocked = menu.dishes.find(d => !d.safe_for_you);
    assert(blocked);
    for (let i = 0; i < 5; i++) await call("add_to_cart", { dish_id: blocked.id });
    await page.getByText(/Its writes are paused/).waitFor();
    await page.getByRole("button", { name: "Check history" }).click();
    await page.getByText(/Verified \d+ decisions/).waitFor();
    await page.getByText(/add to cart · diet/).first().waitFor();
    console.log("Direct loads, limit settings, live approval, retry and pause passed");
  } finally {
    await browser.close();
  }
})();

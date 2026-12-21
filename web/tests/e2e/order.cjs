const { chromium } = require("playwright");
const assert = require("node:assert/strict");
const url = process.env.BASE_URL || "http://127.0.0.1:8080";

(async () => {
  const browser = await chromium.launch();
  try {
    const p = await browser.newPage({ viewport: { width: 1280, height: 850 } });
    p.setDefaultTimeout(8000);
    const errors = [];
    p.on("pageerror", (e) => errors.push(e.message));
    p.on("dialog", async (d) => d.accept());
    await p.goto(url);
    await p.waitForSelector(".dish");
    await p.getByText("Account & MCP").click();
    await p.getByText("Create token").click();
    const token = await p.locator("textarea").inputValue();
    await p.getByText("Done", { exact: true }).click();
    await p.getByText("Light Jain lunch").click();
    await p.waitForSelector("aside .primary");
    const options = {
      headers: {
        Authorization: "Bearer " + token,
        Accept: "application/json, text/event-stream",
      },
    };
    const state = await (
      await p.request.get(url + "/api/state", options)
    ).json();
    assert(state.quote);
    const answer = await p.request.post(url + "/mcp", {
      ...options,
      data: {
        jsonrpc: "2.0",
        id: 1,
        method: "tools/call",
        params: {
          name: "update_cart_item",
          arguments: { dish_id: state.cart.lines[0].id, quantity: 2 },
        },
      },
    });
    assert.equal(answer.status(), 200);
    await p.getByText("Review order", { exact: false }).waitFor();
    await p.click("aside .primary");
    await p.getByText("Confirm order", { exact: false }).click();
    await p.getByText("Cancel order").click();
    await p.locator("aside h3").filter({ hasText: "CANCELLED" }).waitFor();
    await p.reload();
    await p.locator("aside h3").filter({ hasText: "CANCELLED" }).waitFor();
    await p.setViewportSize({ width: 375, height: 760 });
    await p.waitForSelector(".dish");
    assert.equal(await p.evaluate(() => document.body.scrollWidth), 375);
    await p.goto(url + "/evals/");
    await p.getByText("Ordering checks").waitFor();
    assert.deepEqual(errors, []);
    console.log(
      "Browser smoke passed: SSE edit, checkout, cancel, reload, 375px layout, evals.",
    );
  } finally {
    await browser.close();
  }
})();

// Local, captioned rehearsal. Requires a checks stack with paid services off.
const { chromium } = require("playwright");
const { member } = require("../tests/e2e/member.cjs");
const fs = require("node:fs");
const path = require("node:path");
const assert = require("node:assert/strict");
const url = "http://127.0.0.1:8082";
const dir = path.resolve(__dirname, "../../evals/results", process.env.FAST_DEMO ? "rehearsal" : ".");
const size = { width: 1360, height: 820 };

(async () => {
  const browser = await chromium.launch();
  const ctx = await browser.newContext({ viewport: size, recordVideo: { dir, size } });
  await member(ctx.request, url);
  const request = async (method, endpoint, data) => {
    const r = await ctx.request.fetch(url + "/api/" + endpoint, {
      method, data, headers: { "X-Twiggy": "web" },
    });
    assert(r.ok());
    return r.json();
  };
  await request("PATCH", "profile", { allergens: ["peanut"] });
  const { token } = await request("POST", "token", { name: "Lunch assistant", scope: "order" });
  const call = async (name, args = {}) => {
    const r = await ctx.request.post(url + "/mcp", {
      headers: { Authorization: "Bearer " + token, Accept: "application/json, text/event-stream" },
      data: { jsonrpc: "2.0", id: 1, method: "tools/call", params: { name, arguments: args } },
    });
    return (await r.json()).result.structuredContent;
  };
  const p = await ctx.newPage();
  const start = Date.now();
  const cues = [];
  const cue = (text) => cues.push({ time: Date.now() - start, text });
  const wait = ms => p.waitForTimeout(process.env.FAST_DEMO ? 900 : ms);
  const button = name => p.getByRole("button", { name }).first();
  const go = async route => p.goto(url + "/order/#/" + route);
  const send = async text => {
    await p.getByLabel("Message Genie").fill(text);
    await button(/^Send$/).click();
  };
  await p.route("**/*", r => new URL(r.request().url()).origin === url ? r.continue() : r.abort());
  await p.addInitScript(() => {
    window.SpeechRecognition = class {
      start() { setTimeout(() => this.onresult({ results: [[{ transcript: "kuch teekha, veg, no peanuts" }]] }), 1200); }
      stop() { this.onend(); }
      abort() {}
    };
  });
  p.setDefaultTimeout(12000);
  try {
    cue("Twiggy Genie    /    A simulated food order on local PostgreSQL");
    await p.goto(url);
    await wait(8000);
    await go("genie");
    cue("01    /    Start in Hinglish. This recording uses a simulated microphone transcript.");
    await button("Speak your request").click();
    await p.getByText("kuch teekha, veg, no peanuts", { exact: true }).waitFor();
    await wait(3600);
    await button("Stop listening").click();
    await wait(4100);
    cue("Check the words before sending. The request includes a peanut exclusion.");
    await button(/^Send$/).click();
    await wait(8500);
    cue("02    /    A second client reads the same catalog through authenticated MCP.");
    await wait(3200);
    const menu = await call("get_menu", { restaurant_id: "R001" });
    const bad = menu.dishes.find(d => d.reasons.includes("peanut") && !d.reasons.includes("OUTSIDE_CITY"));
    assert(bad);
    const blocked = await call("add_to_cart", { dish_id: bad.id });
    assert.equal(blocked.code, "BLOCKED");
    const visible = await call("get_menu", { restaurant_id: "R023" });
    assert(visible.listing_flagged && visible.listing_reasons.includes("instruction"));
    await p.setContent('<body style="margin:0;background:#fff7e9;color:#2d291f;font:26px Arial;padding:100px"><strong style="color:#a83912">TWIGGY GENIE &nbsp; / &nbsp; LOCAL MCP RESPONSES</strong><h1>Two decisions before checkout</h1><pre style="font:25px/1.5 Consolas;white-space:pre-wrap"></pre></body>');
    await p.locator("pre").evaluate((el, text) => { el.textContent = text; }, JSON.stringify({
      listing_flagged: visible.listing_flagged, listing_reasons: visible.listing_reasons,
      listing_text: visible.listing_text, add_to_cart: blocked.code, reasons: blocked.reasons,
    }, null, 2));
    cue("The server strips a listing instruction and blocks a separate dish tagged peanut.");
    await wait(7200);
    await p.goto("about:blank");
    await go("account");
    await button("Check history").click();
    await p.getByText(/Verified .* decisions/).waitFor();
    await p.getByRole("region", { name: "Security activity" }).scrollIntoViewIfNeeded();
    cue("03    /    The owner can check the security history and revoke the assistant.");
    await wait(9000);
    await go("genie");
    await send("order kadai paneer");
    await button(/^Confirm ₹/).waitFor();
    cue("04    /    A specific request fills the bag. No order has been placed.");
    await wait(8500);
    await go("checkout");
    await button(/^Place order/).waitFor();
    cue("The shared bag is open in the browser. Watch the quantity and total.");
    await wait(7500);
    const line = (await call("view_cart")).lines[0];
    const quantity = Math.floor(2000 / line.price) + 1;
    await call("update_cart_item", { dish_id: line.id, quantity });
    cue("05    /    An MCP edit invalidates the earlier preview. The total updates live.");
    await wait(9500);
    assert.equal((await call("view_cart")).lines[0].quantity, quantity);
    await button(/^Place order/).click();
    await button(/Yes, order for/).waitFor();
    assert.equal((await request("GET", "state")).order, null);
    cue("Above INR 2,000 the first yes is insufficient. Review the full amount again.");
    await wait(9500);
    await button(/Yes, order for/).click();
    await p.getByRole("heading", { name: "It’s ordered" }).waitFor();
    cue("06    /    The second approval places one simulated order.");
    await wait(10000);
    cue("Tracking uses saved timestamps. External map tiles are disabled for this offline run.");
    await wait(15500);
    await go("orders");
    cue("Order history and the assistant share one account. The simulated delivery continues.");
    await wait(9500);
    await go("account");
    await button("Revoke Lunch assistant").click();
    cue("07    /    Revoke the token. Access ends immediately.");
    await wait(9700);
    const revoked = await ctx.request.get(url + "/api/state", { headers: { Authorization: "Bearer " + token } });
    assert.equal(revoked.status(), 401);
    const stamp = ms => new Date(ms).toISOString().slice(11,23).replace(".", ",");
    fs.writeFileSync(path.join(dir, "demo.srt"), cues.map((c,i) =>
      [i+1, stamp(c.time) + " --> " + stamp(cues[i+1]?.time ?? Date.now()-start), c.text].join("\n")).join("\n\n"));
    await ctx.close();
    await p.video().saveAs(path.join(dir, "demo.webm"));
    console.log("Recorded local demo");
  } finally { await browser.close(); }
})();

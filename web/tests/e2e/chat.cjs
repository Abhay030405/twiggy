const { chromium } = require("playwright");
const assert = require("node:assert/strict");
const { member } = require("./member.cjs");
const url = process.env.BASE_URL || "http://127.0.0.1:8080";
(async () => {
  const browser = await chromium.launch();
  const p = await browser.newPage({ viewport: { width: 1440, height: 900 } });
  const errors = [];
  p.on("pageerror", (e) => errors.push(e.message));
  p.setDefaultTimeout(12000);
  await p.addInitScript(() => {
    window.spoken = [];
    window.doubled = [];
    // The live reply must give way to the saved one, never sit beside it.
    new MutationObserver(() => {
      const live = document.querySelector(".gsay.soft")?.textContent;
      const saved = [...document.querySelectorAll(".genieAnswer .gsay")].at(-1);
      if (live && live === saved?.textContent) window.doubled.push(live);
    }).observe(document, { subtree: true, childList: true, characterData: true });
    Object.defineProperty(window, "speechSynthesis", {
      value: {
        getVoices: () => [],
        speak: (u) => {
          window.spoken.push(u.text);
          u.onend?.();
        },
        cancel: () => {},
      },
    });
    window.SpeechSynthesisUtterance = class {
      constructor(text) {
        this.text = text;
      }
    };
  });
  const capture = async (name) => {
    if (process.env.CHAT_SHOTS) {
      await p.waitForTimeout(900);
      await p.screenshot({ path: "../data/" + name + ".png" });
    }
  };
  const button = (name) => p.getByRole("button", { name }).first();
  const send = async (text) => {
    await p.getByLabel("Message Genie").fill(text);
    await button(/^Send$/).click();
    await p.locator('button[aria-label="Send"]:enabled').waitFor();
  };
  try {
    await member(p.context().request, url);
    await p.goto(url + "/order/#/genie");
    await button(/Read replies aloud/).click();
    await send("order kadai paneer");
    await button(/^Confirm ₹/).waitFor();
    await send("swap the paneer for something less spicy");
    await p.getByText(/^Swapped/).waitFor();
    await p.locator(".toolSteps summary").last().click();
    await p
      .locator(".toolSteps code", { hasText: "replace_cart_item" })
      .last()
      .waitFor();
    await capture("review");
    await send("make it 20");
    await button(/^Confirm ₹/).click();
    await button(/^Confirm again/).waitFor();
    assert.equal(await p.locator(".chatTimeline").count(), 0);
    assert.equal(await p.evaluate(() => window.spoken.length), 4);
    assert.deepEqual(await p.evaluate(() => window.doubled), []);
    await p.reload();
    await button(/^Confirm again/).waitFor();
    assert.equal(await p.evaluate(() => window.spoken.length), 0);
    await p.setViewportSize({ width: 375, height: 812 });
    await capture("mobilechat");
    await button(/^Confirm again/).click();
    await p.locator(".chatTimeline").waitFor();
    assert.equal(await p.locator(".chatTimeline").count(), 1);
    assert(await p.evaluate(() => document.body.scrollWidth <= innerWidth));
    await capture("placed");
    await p
      .locator(".chatTimeline li[aria-current=step]")
      .filter({ hasNotText: "placed" })
      .waitFor({ timeout: 30000 });
    assert.deepEqual(errors, []);
    console.log(
      "Chat passed: atomic swap, trace, quantity, double confirmation, speech, reload, mobile receipt.",
    );
  } catch (e) {
    await capture("errorchat");
    console.log(errors, (await p.locator("body").innerText()).slice(-920));
    throw e;
  } finally {
    await browser.close();
  }
})();

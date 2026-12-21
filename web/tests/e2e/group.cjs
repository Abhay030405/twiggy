// Two people share a group order in separate browser sessions.
const { chromium } = require("playwright");
const assert = require("node:assert/strict");
const url = process.env.BASE_URL || "http://127.0.0.1:8080";

(async () => {
  const browser = await chromium.launch();
  try {
    const errors = [];
    async function person(path = "/") {
      const context = await browser.newContext({
        viewport: { width: 1280, height: 900 },
      });
      const p = await context.newPage();
      p.setDefaultTimeout(8000);
      p.on("pageerror", (e) => errors.push(e.message));
      await p.goto(url + path);
      await p.waitForSelector(".dish");
      return p;
    }
    const host = await person();
    await host.getByLabel("Your name").fill("Asha");
    await host.getByText("Start a group").click();
    const code = (await host.locator(".group code").innerText()).trim();
    assert.equal(await host.locator(".toast").count(), 0);

    const guest = await person("/#join=" + code);
    await guest.getByLabel("Your name").fill("Ravi");
    await guest.getByText("Join group").click();
    await guest.getByText("Ravi (you)").waitFor();
    // The host sees the new member without reloading.
    await host.getByText("Ravi", { exact: true }).waitFor();

    for (const p of [host, guest]) {
      await p.getByPlaceholder("Search dishes or restaurants…").fill("D0001");
      await p.waitForFunction(
        () => document.querySelectorAll(".dish").length === 1,
      );
      await p.getByRole("button", { name: "+ Group" }).click();
      await p.locator(".group small").first().waitFor();
    }
    await host.getByText("₹686").waitFor();
    await host.getByText("Lock and review").click();
    await guest.getByText("The host is checking out.").waitFor();
    await host.getByText("Get group quote").click();
    await host.getByText("Place group order · ₹686").click();
    await host.getByText("PLACED · ord_", { exact: false }).waitFor();
    await guest.getByText("PLACED · ord_", { exact: false }).waitFor();

    // Preferences save in place and keep the session.
    await guest.locator("nav button").click();
    await guest.getByRole("button", { name: "peanut" }).click();
    await guest.getByText("Save preferences").click();
    await guest.waitForFunction(() => !document.querySelector("dialog[open]"));
    await guest.reload();
    await guest.waitForSelector(".dish");
    const state = await (await guest.request.get(url + "/api/state")).json();
    assert.deepEqual(state.profile.allergens, ["peanut"]);
    assert.equal(state.group.status, "ordered");
    if (process.env.SCREENSHOT)
      await host.screenshot({ path: process.env.SCREENSHOT, fullPage: false });
    for (const p of [host, guest])
      assert.equal(await p.locator(".toast").count(), 0);
    assert.deepEqual(errors, []);
    console.log(
      "Group smoke passed: invite, live members, lock, quote, one order, preferences.",
    );
  } finally {
    await browser.close();
  }
})();

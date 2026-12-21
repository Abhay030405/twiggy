// Two people share a group order in separate browser sessions.
const { chromium } = require("playwright");
const assert = require("node:assert/strict");
const { member } = require("./member.cjs");
const url = process.env.BASE_URL || "http://127.0.0.1:8080";

(async () => {
  const browser = await chromium.launch();
  try {
    const errors = [];
    async function person(path, joined = false) {
      const context = await browser.newContext({
        viewport: { width: 1280, height: 900 },
      });
      const p = await context.newPage();
      p.setDefaultTimeout(8000);
      p.on("pageerror", (e) => errors.push(e.message));
      if (joined) await member(context.request, url);
      await p.goto(url + path);
      return p;
    }
    const press = (p, name) => p.getByRole("button", { name }).click();
    const host = await person("/order/#/group", true);
    await host.getByLabel("Your name").fill("Asha");
    await press(host, "Start a group order");
    await host.getByText("Flat 4, Lake View", { exact: false }).waitFor();
    const code = (await host.locator("p.code").innerText()).trim();

    // Links sent before the app moved to /order/ still work.
    const guest = await person("/#join=" + code);
    await guest.getByLabel("Your name").fill("Ravi");
    assert.equal(await guest.getByLabel("Invite code").inputValue(), code);
    assert(!guest.url().includes(code));
    await press(guest, "Join group");
    await guest.getByText("Ravi (you)").waitFor();
    // Friends join without an account and never see the host’s address.
    assert.equal(await guest.getByText("Lake View").count(), 0);
    // The host sees the new member without reloading.
    await host.getByText("Ravi", { exact: true }).waitFor();

    // Picks go to the group and leave each person's own bag alone.
    await press(host, "Add or change my dishes");
    await host.getByText("Picking for Asha’s group order").waitFor();
    await host.getByLabel("Search dishes and restaurants").fill("D2114");
    await host.getByRole("heading", { name: "1 dish" }).waitFor();
    await host.locator(".grid .add").click();
    await host.locator(".grid .qty").waitFor();
    await press(host, "Done picking");
    await guest.getByText("Sweet Corner 85").first().waitFor();
    await press(guest, "Add or change my dishes");
    const dish = guest.locator(".menu li").filter({ hasText: "Idli Sambar" });
    await dish.first().locator(".add").click();
    await dish.first().locator(".qty").waitFor();
    await press(guest, "Done picking");
    await host.getByText("2 of 2 people have picked.").waitFor();
    for (const p of [host, guest]) {
      const state = await (await p.request.get(url + "/api/state")).json();
      assert.equal(state.cart.lines.length, 0);
    }

    await press(host, "Lock and review");
    await guest.getByText("Asha is checking the total now.").waitFor();
    assert.equal(
      await guest.getByRole("button", { name: /Place order/ }).count(),
      0,
    );
    await press(host, /^Place order for everyone · ₹/);
    for (const p of [host, guest])
      await p.getByRole("heading", { name: "Ordered for everyone" }).waitFor();

    // Preferences save in place and keep the session.
    await guest.goto(url + "/order/#/prefs");
    await press(guest, "Peanut");
    await press(guest, "Save preferences");
    await guest.getByText(/\d+ hidden by your preferences/).waitFor();
    await guest.reload();
    await guest.getByText(/\d+ hidden by your preferences/).waitFor();
    const state = await (await guest.request.get(url + "/api/state")).json();
    assert.deepEqual(state.profile.allergens, ["peanut"]);
    assert.equal(state.group.status, "ordered");

    // Leaving an ordered group, then closing an open one, both return to the start.
    await press(host, "Close this page");
    await host.getByRole("heading", { name: /^Everyone picks/ }).waitFor();
    await host.getByLabel("Your name").fill("Asha");
    await press(host, "Start a group order");
    await press(host, "Close group order");
    await host.getByRole("heading", { name: /^Everyone picks/ }).waitFor();
    assert.equal(
      (await (await host.request.get(url + "/api/state")).json()).group,
      null,
    );
    for (const p of [host, guest])
      assert.equal(await p.locator(".toast.bad").count(), 0);
    assert.deepEqual(errors, []);
    console.log(
      "Group smoke passed: invite, live members, picks, lock, one order, preferences.",
    );
  } finally {
    await browser.close();
  }
})();

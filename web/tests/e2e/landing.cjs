const { chromium } = require("playwright");
const assert = require("node:assert/strict");
const base = process.env.BASE_URL || "http://127.0.0.1:8080";
(async () => {
  const browser = await chromium.launch();
  try {
    const p = await browser.newPage({ viewport: { width: 1360, height: 820 } });
    const errors = [];
    p.on("pageerror", (e) => errors.push(e.message));
    p.setDefaultTimeout(8500);
    await p.addInitScript(() => {
      window.SpeechRecognition = class {
        start() {
          this.onresult({ results: [[{ transcript: "dosa under 400" }]] });
        }
        abort() {}
        stop() {
          this.onend();
        }
      };
    });
    await p.goto(base);
    const by = (name) => p.getByRole("button", { name, exact: true });
    const dishes = p.locator(".serving");
    await dishes.first().waitFor();
    await p.locator("button.ticket").click();
    await p.getByRole("dialog").getByText("Close", { exact: true }).click();
    await by("Next dish").click();
    await by("Previous dish").click();
    for (const filter of [
      "South Indian",
      "North Indian",
      "Biryani",
      "Chinese",
      "Street Food",
      "Desserts",
      "All",
    ]) {
      await by(filter).click();
      await p.locator('.discovery[aria-busy="false"]').waitFor();
    }
    for (const sort of ["price", "eta", "rating"]) {
      await p.getByLabel("Sort dishes").selectOption(sort);
      await p.locator('.discovery[aria-busy="false"]').waitFor();
      await dishes.first().waitFor();
    }
    await dishes.first().locator(".serve").click();
    await p.getByLabel(/Open bag, 1 items/).click();
    const bag = p.getByRole("dialog", { name: "Your bag" });
    await bag.getByRole("button", { name: /Add one/ }).click();
    await p.getByLabel(/Open bag, 2 items/).waitFor();
    await bag.getByRole("button", { name: /Remove one/ }).click();
    await bag.getByText("Close", { exact: true }).click();
    await by("Next conversation example").click();
    await by("Speak to Genie").click();
    await by("Stop listening").click();
    assert.equal(
      await p.getByLabel("Message Genie").inputValue(),
      "dosa under 400",
    );
    await by("Send request").click();
    await p.getByText("Your conversation", { exact: true }).waitFor();
    await p.locator(".tasting a").click();
    await p.waitForURL("**/order/#/genie");
    await p.getByLabel(/Open bag, 1 items/).waitFor();
    await p.goto(base);
    await dishes.first().waitFor();
    await p
      .locator(".journey")
      .evaluate((el) => window.scrollTo(0, el.offsetTop + 10));
    await by("Add an example portion").click();
    await p.locator(".totalLine").getByText("₹544").waitFor();
    await by("Remove an example portion").click();
    await p
      .locator(".journey")
      .evaluate((el) =>
        window.scrollTo(0, el.offsetTop + window.innerHeight * 0.87),
      );
    await p.locator(".road").waitFor();

    // One wheel turn glides to its target. The pinned story stays pinned.
    const y = () => p.evaluate(() => window.scrollY);
    const settle = async () => {
      for (let last = -1; last !== (await y()); ) {
        last = await y();
        await p.waitForTimeout(250);
      }
      return y();
    };
    await p.evaluate(() => window.scrollTo(0, 0));
    await settle();
    await p.mouse.move(680, 400);
    await p.evaluate(() => {
      window.path = [];
      addEventListener("scroll", () => window.path.push(window.scrollY));
    });
    await p.mouse.wheel(0, 600);
    await p.waitForTimeout(1300);
    const path = await p.evaluate(() => window.path);
    assert(Math.abs((await settle()) - 600) < 3, "wheel lands on 600");
    assert(path.filter((v) => v > 5 && v < 590).length > 8, "wheel is eased");
    await p
      .locator(".journey")
      .evaluate((el) => window.scrollTo(0, el.offsetTop + 100));
    await settle();
    await p.mouse.wheel(0, 200);
    await settle();
    assert.equal(
      await p
        .locator(".pinScene")
        .evaluate((el) => Math.round(el.getBoundingClientRect().top)),
      0,
    );
    const held = await y();
    await p.getByLabel(/Open bag/).click();
    await p.mouse.move(300, 400);
    await p.mouse.wheel(0, 600);
    await p.waitForTimeout(400);
    assert.equal(await y(), held);
    await p.keyboard.press("Escape");
    await p.emulateMedia({ reducedMotion: "reduce" });
    for (const width of [1440, 1024, 820, 768, 680, 390, 360, 320]) {
      await p.setViewportSize({ width, height: 860 });
      await p.evaluate(() => window.scrollTo(0, 0));
      assert.equal(
        await p.evaluate(() => document.documentElement.scrollWidth),
        width,
      );
      const overflow = await p.evaluate(() =>
        [...document.querySelectorAll("button,a,input,select,h1,h2")]
          .filter(
            (e) =>
              e.getBoundingClientRect().width &&
              !e.closest(".filters,.bag,.toast") &&
              (e.getBoundingClientRect().right > window.innerWidth + 1 ||
                e.getBoundingClientRect().left < -1),
          )
          .map((e) => e.textContent),
      );
      assert.deepEqual(overflow, [], String(width) + JSON.stringify(overflow));
    }
    await by("Open menu").click();
    await p.keyboard.press("Escape");
    await by("Open menu").click();
    await p.locator('#mobile-links a[href="/order/#/group"]').click();
    await p.waitForURL("**/order/#/group");
    assert.deepEqual(errors, []);
    console.log(
      "Landing passed: discovery, shared bag, dictation, Genie, example, scroll, navigation and eight widths.",
    );
  } finally {
    await browser.close();
  }
})();

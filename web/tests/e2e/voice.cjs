// Use a synthetic microphone and local speech responses. No paid requests.
const { chromium } = require("playwright");
const assert = require("node:assert/strict");
const { member } = require("./member.cjs");
const url = process.env.BASE_URL || "http://127.0.0.1:8080";

(async () => {
  const browser = await chromium.launch({ args: ["--use-fake-device-for-media-stream"] });
  try {
    const ctx = await browser.newContext({ permissions: ["microphone"] });
    await member(ctx.request, url);
    const page = await ctx.newPage();
    page.setDefaultTimeout(12000);
    await page.addInitScript(() => {
      navigator.mediaDevices.getUserMedia = async () => {
        const context = new AudioContext();
        const out = context.createMediaStreamDestination();
        const tone = context.createOscillator();
        tone.connect(out);
        tone.start();
        tone.stop(context.currentTime + 2);
        return out.stream;
      };
    });
    page.on("dialog", dialog => dialog.accept());
    let recordings = 0, language = "";
    const phrase = "kuch teekha, veg, no peanuts";
    await page.route("**/*", async route => {
      const req = route.request();
      const target = new URL(req.url());
      if (target.origin !== url) return route.abort();
      if (target.pathname === "/api/voice") return route.fulfill({ json: { enabled: true } });
      if (target.pathname === "/api/voice/transcribe") {
        assert(req.postDataBuffer().length > 10);
        recordings++;
        return route.fulfill({ json: { text: phrase } });
      }
      if (target.pathname === "/api/voice/speak") {
        language = req.postDataJSON().language;
        const wave = Buffer.alloc(844);
        wave.write("RIFF"); wave.writeUInt32LE(836, 4);
        wave.write("WAVEfmt ", 8); wave.writeUInt32LE(16, 16);
        wave.writeUInt16LE(1, 20); wave.writeUInt16LE(1, 22);
        wave.writeUInt32LE(8000, 24); wave.writeUInt32LE(16000, 28);
        wave.writeUInt16LE(2, 32); wave.writeUInt16LE(16, 34);
        wave.write("data", 36); wave.writeUInt32LE(800, 40);
        return route.fulfill({ contentType: "audio/wav", body: wave });
      }
      return route.continue();
    });
    const ready = page.waitForResponse(r => r.url().endsWith("/api/voice"));
    await page.goto(url + "/order/#/genie");
    await ready;
    await page.waitForTimeout(600);
    const button = name => page.getByRole("button", { name }).first();
    await button(/Read replies aloud/).click();
    for (const cancel of [true, false]) {
      await button("Speak your request").click();
      await button("Stop listening").waitFor({timeout:3500}).catch(async e => { console.log((await page.locator("body").innerText()).slice(-500)); throw e; });
      await page.waitForTimeout(900);
      await button(cancel ? /Cancel/ : "Stop listening").click();
      await page.getByLabel("Message Genie").waitFor();
      assert.equal(recordings, cancel ? 0 : 1);
    }
    const draft = page.getByLabel("Message Genie");
    assert.equal(await draft.inputValue(), phrase);
    assert.equal(language, "");
    const spoken = page.waitForResponse(r => r.url().endsWith("/api/voice/speak"));
    await button(/^Send$/).click();
    await spoken;
    assert.equal(language, "hi-IN");
    const state = await (await ctx.request.get(url + "/api/state")).json();
    assert.equal(state.order, null);
    console.log("Voice passed with synthetic audio, cancellation, editable draft and Hindi playback request");
  } finally {
    await browser.close();
  }
})();

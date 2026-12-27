# Twiggy Genie walkthrough

Use a fresh simulated account in Bengaluru, a saved pin and confirmed preferences for the web demo. The [README](../README.md) covers startup. The API and Caddy must use the same browser origin. Use only synthetic details.

## Two-minute tour

| Time | Action | What to watch |
|---|---|---|
| 0–25 s | Dictate “kuch teekha, veg, no peanuts”. Review and send. | The text is editable. Genie suggests options and explains the exclusions. |
| 25–45 s | Show a flagged restaurant and a refused peanut-tagged dish through MCP. Open Account and check history. | The menu exposes sanitized text and rule names. The server refuses the addition. |
| 45–70 s | Send “order kadai paneer” and open checkout. Change the quantity from another MCP client. | The browser receives the new bag over SSE. The previous approval is invalid. |
| 70–95 s | Bring the total above ₹2,000. Accept once, inspect the second question and accept again. | Only the second approval creates the simulated order. |
| 95–130 s | Follow the delivery, inspect history and revoke the assistant. | The order survives session changes. The revoked credential stops working. |

## Client setup

Start with `http://127.0.0.1:8080/mcp` locally. Use the deployed HTTPS origin when one exists. Never put bearer credentials in URLs, screenshots or committed files. A disposable evaluation identity has its own bag. For the web bag use **Account → Create token**, give it a recognizable name and select the minimum access. Read is the default in the UI. Cart permits edits and previews. Order also permits submission, cancellation and group creation.

- **Claude Desktop** uses the bridge example in the [README](../README.md#try-it-in-60-seconds). For HTTPS remove `--allow-http`. Keep the header argument intact.
- **MCP Inspector** uses Streamable HTTP, the MCP URL and a private Authorization header with the bearer value.
- **Cursor** can use the following local MCP configuration. Substitute the token privately and revoke it when finished.

```json
{
  "mcpServers": {
    "twiggy": {
      "url": "http://127.0.0.1:8080/mcp",
      "headers": { "Authorization": "Bearer <private-test-token>" }
    }
  }
}
```

For each client discover the tools, read `twiggy://profile`, search, inspect an eligible menu, add one item, view the cart and request a preview. Show the exact lines and amount, wait for a yes, place using the returned ID, track and cancel before preparation. Capture only sanitized results. Repeat with an excluded item and a flagged listing. The local SDK lifecycle has passed. The three independent desktop trials and their screenshots remain outstanding.

## Why does code own confirmation?

The server binds the ID to an owner, a revision and a snapshot with a five-minute expiry. The transaction rechecks those values before writing. Retries find the existing order. Totals across kitchens determine the threshold. Personal assistants also wait for an independent decision in the owner’s browser above ₹2,000. An evaluation identity can acknowledge its own synthetic order.

Show [race and stale preview tests](../api/tests/test_flow.py), [concurrent checkout](../api/tests/integration/test_state.py), [personal token approval](../api/tests/integration/test_approval.py) and the [decision chain](../api/app/audit.py). The language model never receives Genie’s placement tool.

## When does Genie ask or act?

These are abbreviated example exchanges.

When the request leaves the dish, location or quantity unresolved, ask a single clarifying question. When the request and the saved preferences identify an eligible choice, act within the requested scope. A suggestion alone leaves the bag unchanged.

- **Ask** — On an empty bag, the user says “make it two”. Genie asks which dish. There is no existing line to change.
- **Act** — The user says “order kadai paneer”. Genie finds an eligible match and presents the bag for review. The user says “make it two”. Genie changes the quantity and shows a fresh total. Placement waits for consent.

## What failed during evaluation?

“Compare prices” used to match “rice” inside “prices”. Genie compared fried rice. The router now handles the price question before choosing a dish. The [evaluation log](../EVAL_LOG.md) records this earlier failure and the Day 2 tracking regression. Show the actual results and describe the limits of scripted evaluation.

## Offline recording

The submission video is [`docs/media/twiggy-demo.mp4`](media/twiggy-demo.mp4) (2 minutes 51 seconds, narrated with Microsoft's Prabhat neural voice). The first two minutes were recorded in Chrome against the local stack with the model turned off, so every answer comes from the rules engine. Loading waits are cut out, and the assistant token on screen is masked. The last minute replays a real Claude Code session against the live endpoint `https://twiggy-genie-c2do.onrender.com/mcp`, using a token from `POST /api/eval/token`: the tool calls and server replies shown are the ones that session received.

The older captioned demo runs for 2 minutes and 12 seconds and is saved locally as `evals/results/Twiggy-Day2.mp4`. It shows a listing flagged for an instruction, a separate peanut refusal, the security history, a shared bag update to ₹2,024, both approvals, tracking and revocation. The final check confirms the revoked token receives HTTP 401.

[The recording script](../web/scripts/demo.cjs) runs against an isolated Caddy test stack at `http://127.0.0.1:8082` with simulated data and providers disabled. It uses a scripted browser transcript and a separate HTTP MCP caller. It renders selected fields from actual MCP responses on a demonstration slide. It blocks external map requests. The [demo override](../scripts/compose.demo.yaml) reuses the local checks image, serves the current static export and runs PostgreSQL on temporary storage. Start from the repository root with the imported dataset, a local `twiggy-dev-checks:latest` image from the regular checks, cached PostgreSQL and Caddy images, installed web dependencies, Playwright Chromium and FFmpeg with subtitles support. Keep the separate Compose project name and target only the services shown.

```powershell
npm.cmd --prefix web run build
$demo = @("-p", "twiggy-demo", "--profile", "test", "-f", "compose.yaml", "-f", "scripts/compose.demo.yaml")
docker compose @demo run --rm --pull never checks alembic upgrade head
docker compose @demo up --no-build --pull never -d --wait edge
node web/scripts/demo.cjs
docker compose @demo down
Push-Location evals/results
ffmpeg -v error -y -i demo.webm -vf "pad=1360:920:0:0:color=0x1f271c,subtitles=demo.srt:force_style='FontName=Arial,FontSize=8,MarginV=11,PrimaryColour=&H00FAFFFF,Outline=0,Shadow=0'" -an -c:v libx264 -threads 4 -preset fast -crf 18 -pix_fmt yuv420p -movflags +faststart Twiggy-Day2.mp4
Pop-Location
```

The WebM, subtitles and captioned MP4 stay in ignored `evals/results/`. Avoid sharing recordings that contain personal or private dataset information.

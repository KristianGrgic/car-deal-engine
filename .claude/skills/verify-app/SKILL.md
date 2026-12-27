---
name: verify-app
description: Launch, health-check, drive, and collect evidence for this app in the browser. Read before any browser verification or bug reproduction here. Also the launch recipe for the run skill.
---

# Verify this app

Status: executed on 2026-12-27, except the lines marked DRAFT.

Read this whole file before touching the browser. Follow the recipes as written. If a recipe is wrong, fix the recipe in the same run and say so in your report.

## Launch

Never open, print or copy `.env`. It holds real API keys.

- Command, from the repo root: `MARKETCHECK_CONFIG=config/marketcheck_sandbox.toml .venv/bin/uvicorn src.api.app:app --port 8765`
- Never start it without `MARKETCHECK_CONFIG`. The default is the live, paid price service.
- URL once up: http://localhost:8765/
- Clean data: nothing to reset or seed. The app stores nothing except the daily call count in `data/raw/marketcheck/sandbox_calls.txt`. No login, no test credentials.
- Ready check: `curl -s localhost:8765/api/families` answers with five names. This takes about 4 seconds.

## Doctor

- Backend reachable: `/api/families` answers `["FIESTA","GOLF","CORSA","QASHQAI","YARIS"]`.
- On the sandbox: after a search, the page says "Calls used today: N of 2,000". Any other maximum means that the wrong service is in use. Stop at once.
- Frontend served: the title is "Used car check" and the Model list is filled.
- Logged in as: no login.
- Internet: the page loads Vue from unpkg.com. Without it the page is blank.
- Known noise: Chrome itself logs a console error for each HTTP error answer (seen with 422) and each failed request. No others were seen.

## Drive

`scripts/cdp.mjs` drives a separate headless Chrome with an empty profile, sends real mouse and key events, and saves screenshots to disk. It needs Node 22 and no packages. The Browser pane of the desktop app also opens the page, but was not used for evidence, because its screenshots do not go to disk.

Start Chrome:

```
"/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" --headless=new --remote-debugging-port=9333 \
  --user-data-dir=<temp folder>/profile --no-first-run --no-default-browser-check about:blank &
```

Then, in a script in the temp folder:

```
import { open } from "<repo>/.claude/skills/verify-app/scripts/cdp.mjs";
const p = await open("http://localhost:8765/");
await p.until(`document.querySelectorAll("#family option").length > 0`);
await p.click("form button");
await p.until(`!document.querySelector("form button").disabled`);
await p.shot("<evidence folder>/01.png", { full: true });      // or { selector: "article" }
console.log(p.console, p.requests);
```

- Send with Enter: `p.click("#budget")`, then `p.key("Enter", { text: "\r" })`.
- One card: `p.shot(path, { selector: "article:nth-of-type(3)" })`.
- Close-ups without another search: `fakeNext(p, savedRealAnswer)` shows the saved answer again.
- Read an answer from the network: `await p.body(p.requests.findLast((r) => r.url.includes("/api/search")).id)`.
- Phone width: `await p.size(375, 812, true)`.
- No connection: `p.send("Network.emulateNetworkConditions", { offline: true, latency: 0, downloadThroughput: -1, uploadThroughput: -1 })`.
- Main navigation: none, the app is one page.

Gotchas:

- A search takes 7 to 11 seconds and up to 21 sandbox calls. The limit is 2,000 calls a day. Use faked answers where real data is not the point.
- The drop-down of a `<select>` is not part of the page in headless Chrome. Use `p.pick("#family", "YARIS")`, or focus the list and type the first letter.
- `p.fill` clicks, selects the old value and types. After Tab, the browser selects the old value itself.
- The sandbox data changes. Expect other cars and other counts than in the feature map.

## Evidence

- Save screenshots to the folder that the brief names, else to `.claude/verify-evidence/<YYYY-MM-DD>-<feature>/` (DRAFT: this second folder was not used yet). One per acceptance criterion, named `<nn>-<criterion-slug>.png`. Put "real" or "faked" in the name.
- Report a table: criterion, pass or fail, screenshot path, real or faked. "Inconclusive" is a fail.
- Never weaken the journey to make it pass.

## Cleanup

- Stop the server and Chrome by the process ids that you started. Do not use `pkill`, the user may run Chrome.
- Data to remove: the temp Chrome profile. Nothing in the app.

## Maintenance

After a shipped frontend feature, the worker that verified it updates this file and `features/`: one source pass (what changed in the code) and one live pass (drive it once). Remove entries for removed features.

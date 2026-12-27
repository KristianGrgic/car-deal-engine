# Demo page

The user picks a car model, a budget and a top mileage, and gets one card per car with a verdict and the numbers behind it.

Status: executed on 2026-12-27.

## Entry points

- Search form at http://localhost:8765/, sent with the Search button.
- The same form, sent with Enter from a field (keyboard only).
- Result cards, below the form after a search.

## Journey

1. Open the page. The Model list shows Fiesta, Golf, Corsa, Qashqai, Yaris. Budget is 9000, top mileage is 60000, miles a year is empty with the hint "Leave empty to use an average."
2. Click Search. The button says "Searching…" and is disabled. A text and a moving bar show until the answer comes.
3. "10 Fiesta cars checked" and the cards appear. Each card has the verdict as the largest text, one badge per label in `top_picks`, the car line (asking price from `price.asking`), four blocks (price, this car's record, the model's MOT defect record, yearly cost) and the limits in small print. Each block shows the engine's `sentences` as they come, then its visual part: price scale, flags with "Ask the seller: ...", table of value lost, fuel and tax.
4. Below the cards: "Calls used today: N of 2,000". The data source line is on the page once.
5. Search again with another model. The old cards go away when the wait starts.
6. Set miles a year to 12000 and search for Fiesta. The cost block says "Based on 12,000 miles a year" and the fuel part is higher than before.
7. Tab through the form, type the values and press Enter. Each field shows a 3 px blue outline.

## Sub-features

Seen with real sandbox data on 2026-12-27:

| State | How to reach it |
|---|---|
| Fair deal; Good car, pricey; Not enough data; one and three warnings; costs; a card with three badges | Fiesta, 9000, 60000 |
| Strong candidate, unusually cheap | Qashqai, 8000, 60000 |
| Engine size missing | Golf, 9000, 60000 (not re-run since the record wording changed) |
| No cars | budget 1, top mileage 1 (costs one call) |
| HTTP 422: "The search did not work. Please try again." (no sandbox call) | `document.querySelector("form").noValidate = true`, then budget -5. The browser stops this input otherwise |
| Failed request | no connection, see SKILL.md |
| Model list does not load | block `*/api/families` with `Network.setBlockedURLs`, then load the page |

Not produced by the sandbox, so faked with `scripts/fake.mjs`:

| State | Faked answer |
|---|---|
| Check carefully, Risky at this price, Skip | `answer()` |
| Unusually cheap, a card with no badge, negative value lost | `answer()` |
| Hybrid note, more defects than similar cars, every value missing (with reason sentences, and with empty `sentences` lists) | `answer()` |
| "MOT history not available" (record status `unknown`, last card) | `answer()` |
| Stopped early, with and without cars | `answer({ stopped_early: "...", cars: [...] })` |
| HTTP 400 and 500: "The search did not work. Please try again." | `fakeNext(p, {}, { status: 500 })` |
| Request does not reach the server: "The search did not work. Check your connection and search again." | `fakeNext(p, {}, { status: 0 })`. Real ways: offline (SKILL.md), or stop the server with the page open |

How to fake: save the body of one real Fiesta search to a temp file and set `REAL_ANSWER` to its path. Then:

```
import { answer, fakeNext } from "<repo>/.claude/skills/verify-app/scripts/fake.mjs";
await fakeNext(p, answer());        // replaces fetch in the page for the next search only
await p.click("form button");
```

If the shape of the answer or a sentence template in `config/layer6.toml` changed, update `fake.mjs` first. Delete the saved real answer at the end of the run.

## What to look at

- `null`, `NaN`, `undefined` nowhere in `document.body.innerText`, also with every value missing.
- `scrollWidth` equals `clientWidth` at 375 px, with the faked cards (longest texts) and with real cards.
- No seller, number plate or link in the page text or in the body of `/api/search`.
- Requests go only to localhost and unpkg.com.

## Gotchas

- The yearly cost is often missing in the sandbox. The first two Fiesta cards had one.
- "Cheapest to own" needs two eligible cars with a cost. A car whose model records more defects is not eligible, so a search can have no such badge (seen with Qashqai).
- An HTTP 500 and a lost connection show different texts. Check both.
- After any error, search once more (a faked answer is enough) to see that the form still works.

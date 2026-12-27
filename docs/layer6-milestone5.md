# Milestone 5 result: verdict, interface and result card

Run on 27 December 2026. Local only. The live numbers below are our own counts from two
searches on the live price source; nothing from it was saved (docs/decisions.md, decision 12).

## Answer

The engine now gives one verdict per ad and shows it on a card. A search runs end to end on
live ads: price range, model record, this car's record, yearly cost, verdict and top picks.
One thing is not real yet: the history of the car in an ad is a stand-in, a real history of
a similar car (decision 27). No demo goes to people outside before the lookup by number
plate replaces it (decision 28).

## How one search runs

1. The buyer picks a model family, a budget, a top mileage and, if wanted, miles per year.
2. The engine fetches up to 10 matching ads, with an asking price up to the budget plus 5%.
3. For each ad it asks the price source twice: what similar cars cost, and what the same
   model costs three years older.
4. It adds the model's MOT record, the stand-in history and the yearly cost from our own data.
5. Price position and record give the verdict. The cars are ordered by verdict, then by
   yearly cost. Up to three top-pick labels are given.

One search costs at most 21 calls: one for the ads and two per car. A car that fails a check
on the ad itself costs none. The limit is 100 calls a day (decision 31).

## The verdict

| | Below the range | Inside | Above |
|---|---|---|---|
| Record clean or minor concerns | Strong candidate | Fair deal | Good car, pricey |
| Record with flags | Check carefully | Risky at this price | Skip |

Without a price position or without a history: "Not enough data".

Example, invented numbers: a Fiesta asks £7,400 and similar cars cost £8,200 to £9,400, so
the price is below the range. With a clean record the verdict is "Strong candidate". With a
mileage drop in its history it is "Check carefully".

Top picks, among cars with "Strong candidate" or "Fair deal" whose model does not record more
defects than similar cars: "best overall" is the first in the order; "cheapest to own" has
the lowest yearly cost; "lowest risk" has no warning and the lowest model ratio. One car can
carry several labels. A label that compares is given only when two cars can be compared.

## What was built

| Part | File | What it does |
|---|---|---|
| Stand-in history | `src/ingest/mot_histories.py` | A real history of the same family and year of first use, with the last reading closest at or below the ad's mileage |
| Verdict and sentences | `src/layers/layer6_rank_explain.py`, `config/layer6.toml` | Verdict, one sentence per part, limits, order, top picks |
| Search through all parts | `src/api/engine.py` | One search in, result cards out |
| Interface | `src/api/app.py` | `/api/families`, `/api/search`, and the page |
| Page | `web/` | Search form and one card per car |
| Daily call limit | `src/ingest/marketcheck.py` | 100 calls a day, safe for searches at the same time |

Start it on the free sample data:

```
MARKETCHECK_CONFIG=config/marketcheck_sandbox.toml .venv/bin/uvicorn src.api.app:app --port 8000
```

Without the variable it uses the live, paid service. The page is at `http://127.0.0.1:8000/`.

## Two live searches

| | Fiesta, up to £9,000, up to 60,000 miles | Qashqai, up to £14,000, up to 60,000 miles |
|---|---|---|
| Cars | 10 | 10 |
| Time | 9 seconds | 9 seconds |
| Strong candidate | 2 | 1 |
| Fair deal | 0 | 5 |
| Good car, pricey | 2 | 1 |
| Not enough data | 6 | 3 |
| With a price verdict | 4 | 7 |
| With a yearly cost | 6 | 4 |
| With a model record | 10 | 10 |
| Record: clean | 10 | 9 |
| Record: minor concerns | 0 | 1 |
| Calls | 17 | 17 |

Reasons for "Not enough data": prices of similar cars too spread out (4 Fiestas), a write-off
category (2 in each search), fewer than 20 similar cars (1 Qashqai).

No seller, plate, phone or link is in any answer.

## What the numbers say

1. **The whole chain works on real ads**, in about 9 seconds per search.
2. **"Not enough data" is common**: 9 of 20 cars. The main cause is again the limit on the
   spread of prices (milestone 2), then write-offs, which the brief excludes on purpose.
3. **Almost every stand-in record is clean.** With 20 cars that says little. On 50,000 real
   histories 76% were clean (milestone 3).
4. **The model record changes the top picks.** In the Qashqai search the one "Strong
   candidate" got no label, because its model records more MOT defects than similar cars.

## Checks

- 467 tests pass.
- Two review rounds and a fit review. The fit review moved every sentence a buyer reads into
  one place, `config/layer6.toml`.
- A browser check of the page against 12 criteria, with screenshots, on the sample data and
  with faked answers for the states the sample data does not produce. The checklist is kept
  in `.claude/skills/verify-app/`.

## Limits

- The history is a stand-in. It is a real history, but of another car.
- Local only. Not hardened for a deployment: no guard against another website starting
  searches, a counter that is safe inside one app only, no review of the wording by a lawyer.
- A search waits for up to 21 answers one after another.
- 100 calls a day is about five searches.
- Warnings not active: old ad with price cuts, open recall (decision 32).
- Search filters are family, budget and top mileage only (decision 30).
- Vue is loaded from a public address. Without a connection to it the page stays blank.

## Open points to decide

1. An unusually cheap car with a clean record can be "best overall", next to the note "ask
   why it is this cheap".
2. A price £1 below the range and a price £1 above it give different verdicts.
3. A yearly cost below zero is shown as a negative amount.
4. The spread limit of 0.25 leaves many cars without a price verdict (milestone 2).

## Not built in Milestone 5

- The lookup of one car's history by number plate.
- A deployment.
- The other filters of Layer 1: seats, body type, fuel, age.

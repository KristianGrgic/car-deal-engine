# Car deal engine

Helps people who do not know cars to choose a used car. It reads a car ad, checks it against public records, and returns a verdict with reasons in plain words.

This is a UK demo build. It runs locally only and is not deployed.

## What it does

For each ad, the engine answers four questions:

| Question | How | Code |
|---|---|---|
| Is the price fair? | Compares the asking price with the prices of similar cars on sale | `src/layers/layer2_fair_price.py` |
| Is this model reliable? | Compares the model's MOT defect record with similar cars | `src/layers/layer3_model_risk.py` |
| Is this car's history clean? | Applies rules to the car's MOT history (mileage, corrosion, repeated advisories) | `src/layers/layer4_car_record.py` |
| What does it cost per year? | Adds value lost, fuel and tax | `src/layers/layer5_cost_to_own.py` |

`src/layers/layer6_rank_explain.py` combines the answers into one verdict, for example "Strong candidate" or "Check carefully", and ranks the cars.

## Data sources

- **MOT test results**: DVSA anonymised bulk data, Open Government Licence.
- **Car ads and prices**: MarketCheck API. No answer from MarketCheck is saved to disk.

The engine keeps no personal data and does not scrape any website.

## Setup

```bash
python -m venv .venv
.venv/bin/pip install -r requirements.txt
```

Put your MarketCheck keys in a `.env` file in the project folder. Git ignores this file.

```
MARKETCHECK_API_KEY=...
MARKETCHECK_SANDBOX_API_KEY=...
```

The MOT data is not in the repository. See `docs/data-notes.md` for the files and how to prepare them.

## Run

Start the demo page on the free sandbox data:

```bash
MARKETCHECK_CONFIG=config/marketcheck_sandbox.toml .venv/bin/uvicorn src.api.app:app --port 8000
```

Then open `http://127.0.0.1:8000/`.

Without `MARKETCHECK_CONFIG`, the app uses the live, paid service. A limit of 100 calls a day applies.

## Tests

```bash
.venv/bin/pytest
```

## Known limits

- Five model families are covered: Ford Fiesta, Volkswagen Golf, Vauxhall Corsa, Nissan Qashqai, Toyota Yaris.
- Petrol and diesel only. Hybrid and electric cars get no model record.
- A lookup of one car's MOT history by number plate is not built yet. The demo uses the history of a similar car from the bulk data as a stand-in. The app must not go live before the real lookup replaces it.
- Repairs and insurance are not part of the yearly cost.

## Documents

- `docs/PROJECT_BRIEF.md`: the specification.
- `docs/decisions.md`: every decision and its reason.
- `docs/data-notes.md`: facts about the data sources.
- `docs/layer*-milestone*.md`: results of each milestone.

# Used-car deal engine: project brief and engine spec

Handoff from the research chat. Version 2, 26 December 2026. Nothing is built yet.
Companion document: `Used-car deal engine explained.pdf` (11-page plain-language guide; sources on its last page).

## How to use this document

- **Decided** items are fixed. Ask before changing them.
- **Starting values** are first guesses. Change them when the data gives a reason, and log the change in `docs/decisions.md`.
- **Unverified** items were not checked in the research chat. Check them before relying on them.
- If the data contradicts this spec (a column is missing, a code means something else), stop and report it. Don't improvise a substitute silently.

## 1. Goal

An engine that helps people who don't know cars pick a good used car. It reads car ads, checks them against public records, and returns a short list with a price verdict and reasons.

- **Business model:** B2B. Sold to dealer groups, marketplaces, lenders or insurers as an API plus an embeddable widget.
- **Demo market:** UK, because its inspection data is open.
- **Target market later:** Slovenia. The engine stays the same; the data sources are swapped.
- **Shape of the project:** mostly backend (data pipeline and API). A thin frontend (result card widget and demo page) comes at milestone 5.

## 2. Decided

- No scraping of Avto.net or DoberAvto. Both sites' terms rule it out, and EU database right adds risk.
- UK first: open MOT data for car records, MarketCheck UK for ads and prices.
- Six layers, each testable on its own.
- **Core rule:** a low price counts as a good deal only when the car's record is clean. Cheap with a poor record is labelled "check carefully", never "great deal".
- Show a price range, never one "true" price. Say "priced above similar cars", not "overpriced".
- Show no verdict when data is thin. Every published number carries its sample size.
- Layer 3 output is called "MOT defect record versus similar cars", not a "reliability score". The MOT does not test the engine, clutch or gearbox.
- Paying partners can never influence a verdict.
- No personal data: don't store seller names, phone numbers or keeper details.

## 3. Data sources

| Source | Use | Where | Status |
|---|---|---|---|
| DVSA anonymised MOT results (bulk) | Layer 3 | https://open.data.dvsa.gov.uk/mot-anonymised/index.html | Free, Open Government Licence v3.0 |
| DVSA MOT History API (by plate) | Layer 4 | https://documentation.history.mot.api.gov.uk | Free, needs registration. Rate limits: unverified |
| DVLA Vehicle Enquiry Service API | Layers 1, 5 | https://developer-portal.driver-vehicle-licensing.api.gov.uk | API key. Terms: unverified |
| DfT vehicle licensing data files | Layer 3 (survival, later) | https://www.gov.uk/government/statistical-data-sets/vehicle-licensing-statistics-data-files | Free download |
| VCA fuel consumption and CO2 | Layer 5 | https://www.vehicle-certification-agency.gov.uk/fuel-consumption-co2/ | Free download; read terms |
| MarketCheck UK | Layers 2, 4 | https://marketcheck.uk/pricing and https://docs.marketcheck.com/uk | Paid, free calls to start. Licence: unverified |

### MOT bulk files (checked on the DVSA page, 26 Dec 2026)

Base URL: `https://edh-dvsa-data-gov-uk-files-prod.s3.eu-west-1.amazonaws.com/`

- Results: `dft_test_result_extracts_2025.zip`, `dft_test_result_extracts_2024.zip`
- Failure items: `dft_test_item_extracts_2025.zip`, `dft_test_item_extracts_2024.zip`
- Lookup tables: `lookup.zip`, plus `dft_item_detail_extract.csv`, `dft_item_group_extract.csv`, `dft_mdr_test_outcome_extract.csv`, `dft_mdr_test_type_extract.csv`, `dft_mdr_fuel_type_extract.csv`
- User guide for data after May 2018: `mot-testing-data-user-guide-v5.1.odt`

**Unverified: column names and code values.** Read the user guide first. Expected from memory, to confirm: the results file has a test id, an anonymised vehicle id, test date, test class, test type, test result, mileage, postcode area, make, model, fuel type, cylinder capacity and first-use date. The item file links a test id to a defect id with a type code and a dangerous marker.

### MOT history record, per plate (checked in the API docs, 26 Dec 2026)

- Vehicle: `registration`, `make`, `model`, `fuelType`, `engineSize`, `firstUsedDate`, `registrationDate`, `manufactureDate`
- Each test in `motTests`: `completedDate`, `expiryDate`, `testResult` (PASSED or FAILED), `odometerValue`, `odometerUnit` (MI or KM, casing is inconsistent), `odometerResultType` (READ or NO_ODOMETER)
- Each item in `defects`: `type` (DANGEROUS, MAJOR, MINOR, ADVISORY, PRS), `text`, `dangerous` (true or false)
- An outstanding-recall flag was reported for the live API response but is not in the bulk format. Unverified.
- Older tests may use other defect type values. Handle unknown values without failing.

### Joins

- **By plate (exact):** ad → MOT history and DVLA details for that car.
- **By attributes (fuzzy):** ad → model statistics, on make, model, fuel, engine size and year. Names differ between sources, so keep a hand-made matching table in `src/joins/` and report the share of ads that fail to match.

## 4. Engine spec

Shared definitions:

- **Age** = whole years between first-use date and test date (or today, for an ad).
- **Mileage band** = 20,000-mile steps: 0 to 19,999, 20,000 to 39,999, and so on. Top band 160,000 and over.
- **Engine bucket** = cylinder capacity rounded to the nearest 100 cc.
- **Model unit** = make + model + fuel + engine bucket.
- **Cell** = age × mileage band × fuel.

### Layer 1: Match needs

- **Input:** budget, seats, body type, fuel, maximum age, maximum mileage, yearly mileage.
- **Method:** fixed filters on ads. Allow asking price up to budget + 5% (starting value), to leave room for negotiation.
- **Output:** list of ads that pass.
- **Not included yet:** advice rules such as "which fuel suits which driver". Add them only after a mechanic has reviewed them.

### Layer 2: Fair price

**Version 0, comparables (works with few API calls):**

1. Comparables = ads with the same make, model, fuel and engine bucket, registration year ± 1, mileage ± 10,000.
2. `P25`, `P50`, `P75` = quartiles of their asking prices.
3. `gap = (asking − P50) / P50`.
4. Position: **below** if asking < P25, **inside** if P25 ≤ asking ≤ P75, **above** if asking > P75.
5. **Unusually cheap** if gap ≤ −15%. Add the note "ask why it is this cheap".

**Version 1, model (once enough ads are stored and the licence allows it):**

- Gradient-boosted quantile regression (for example LightGBM) on log asking price, for the 0.25, 0.5 and 0.75 quantiles.
- Features: make, model, trim, fuel, transmission, engine size, body type, age in months, mileage, seller type, region, listing month.
- Evaluate on a time-based holdout: train on older ads, test on newer ones. Report median absolute percentage error per model, and check that about half of held-out ads fall inside P25 to P75.

**No verdict when** (starting values): fewer than 20 comparables; (P75 − P25) / P50 above 0.25; price under £1,500 or over £50,000; car older than 15 years; write-off category or import.

### Layer 3: Model risk

1. **Tests counted:** cars only, normal tests only, no retests. Drop rows with missing or implausible mileage. Confirm the codes for these in the user guide.
2. **Outcome per test:** `serious = 1` if the test recorded at least one Major or Dangerous defect, whether or not it was fixed on the spot. Counting it this way avoids differences between test stations in how fails are recorded.
3. **Two versions of the outcome:**
   - `serious_any`: any defect group.
   - `serious_core`: only brakes, suspension, steering, body and structure (including corrosion), exhaust and emissions. Excludes lamps, wipers and washers, tyres, number plates. Map these from the item group lookup.
   - The score uses `serious_core`. Report `serious_any` beside it.
4. **Baseline:** for each cell, `p_cell = serious tests / all tests`, over all cars.
5. **Expected for a model unit:** `E = Σ p_cell` over that unit's tests (each test contributes the baseline rate of its own cell).
6. **Observed:** `O = number of serious tests` for that unit.
7. **Ratio:** `R = O / E`. 1.0 means the same as similar cars.
8. **Small samples:** `R_adj = (O + k × R_make) / (E + k)`, with `k = 50` (starting value) and `R_make` the same ratio computed for the whole make.
9. **Uncertainty:** approximate 95% range `R × exp(± 1.96 / √O)`.
10. **Labels** (starting values, from one published analysis): R ≤ 0.8 "fewer defects than similar cars"; R ≥ 1.25 "more defects"; otherwise "about the same". Apply a label only when the uncertainty range does not cross 1.0.
11. **No score when** the unit has fewer than 20,000 tests (starting value from the same analysis; test whether 5,000 is enough) or O < 100.
12. **Detail outputs:** the same ratio per defect group, and per age band, to show which parts fail and from what age.

Known biases to report with results: taxi and fleet use, survivorship at very high mileage, no data before a car's first MOT at three years old.

### Layer 4: This car's record

Input: MOT history for the plate, the ad's history, seller type. Convert kilometres to miles first.

| Flag | Rule | Points |
|---|---|---|
| Mileage drop | A reading at least 1,000 miles below the previous test | 3 |
| Mileage mismatch | Ad mileage at least 1,000 miles below the last test reading | 3 |
| Structural corrosion | "corro" or "rust" in a Major or Dangerous defect text in the last three tests | 3 |
| Corrosion advisory | The same words in an advisory in the last three tests | 2 |
| Repeated advisory | The same advisory text in two tests in a row | 2 |
| Recent serious fail | Last test failed on brakes, suspension, steering or structure | 2 |
| Open recall | Outstanding recall, if the API provides it | 2 |
| Many advisories | Five or more advisories at the last test | 1 |
| Test gap | More than 18 months between tests | 1 |
| Stale ad | Listed over 60 days with two or more price cuts | 1 |
| Private seller | Seller is not a dealer | 1 |

- **Possible recording error:** if a mileage drop looks like a unit switch (ratio near 1.61) or a single wrong digit, score 1 instead of 3 and say so.
- **Record status:** `flags` if any 3-point flag or total ≥ 3; `clean` if total ≤ 1; otherwise `minor concerns`. All points and thresholds are starting values.
- **No history:** cars without any test are `unknown`, not `clean`.
- Each flag produces one plain sentence and one question to ask the seller. Never state fraud.
- **Later:** learn the points from the bulk data, by checking which flags predict a serious defect at the next test.

### Layer 5: Cost to own

Inputs: holding period `H` (default 3 years), yearly mileage `M` (from the buyer; no sourced default yet).

- **Value lost** = asking price − `P50` for the same model unit at age + H and mileage + H × M, from Layer 2.
- **Fuel** = `M × H × (L/100km ÷ 62.137) × 1.2 × price per litre`. The 1.2 is the real-world uplift (starting value). Don't apply this to plug-in hybrids; mark their fuel cost as unreliable. Electric cars: later.
- **Tax** = yearly vehicle tax × H, from a rates table in config. Current rates: unverified.
- **Repairs** = placeholder. There is no data source yet. Keep it as a config table by age band, scaled by the Layer 3 ratio limited to 0.7 to 1.5, and label it as an estimate everywhere.
- **Cost per year** = (value lost + fuel + tax + repairs) / H. Also give a low and high figure using P25 and P75 for the future value.
- Insurance is not included. The data is not open.

### Layer 6: Rank and explain

Verdict from price position (Layer 2) and record status (Layer 4):

| | Below range | Inside range | Above range |
|---|---|---|---|
| **Clean** | Strong candidate | Fair deal | Good car, pricey |
| **Flags** | Check carefully | Risky at this price | Skip |

- `minor concerns` uses the Clean row and lists the concerns.
- `unknown` record or no price verdict: show "not enough data", no verdict.
- A Layer 3 label of "more defects" doesn't change the cell. It is shown as a reason and keeps the car out of the top picks unless the buyer asks for that model.
- **Order within a cell:** cost per year, lowest first.
- **Top picks:** up to three from "Strong candidate" and "Fair deal": best overall, cheapest to own, lowest risk (no flags and lowest R).
- **Reasons:** one sentence per layer, each with its number and sample size. Example: "Compared with 34 similar cars: same model and engine, 2016 to 2018, 50,000 to 70,000 miles."

Example API result for one ad (shape only, invented values):

```json
{
  "verdict": "Good car, pricey",
  "price": {"asking": 9600, "p25": 8250, "p50": 8700, "p75": 9200, "position": "above", "n_similar": 34},
  "model_risk": {"ratio": 0.92, "label": "about the same", "tests": 41200},
  "record": {"status": "clean", "points": 0, "flags": []},
  "cost_per_year": {"mid": 2450, "low": 2200, "high": 2750, "years": 3},
  "reasons": ["...", "..."],
  "limits": ["Condition, service history and extras are not visible to us."]
}
```

## 5. Milestones

**Milestone 1: Layer 3 on five models. Start here.** Free data only, and it tests the riskiest assumption: that MOT statistics separate good models from bad ones.

1. Read the DVSA user guide and lookup tables. Write the real schema into `docs/data-notes.md`.
2. Download the 2024 and 2025 results and failure-item files. Expect tens of millions of rows per year.
3. Convert to Parquet and query with DuckDB.
4. Build the baseline table per cell.
5. Pick five high-volume model families (for example Ford Fiesta, VW Golf, Vauxhall Corsa, Nissan Qashqai, Toyota Yaris; confirm volumes from the data).
6. Compute O, E, R, R_adj and the uncertainty range per model unit.
7. Backtest: rank model units by R on 2024, then on 2025, and report the rank correlation.

**Done when** there is a table per model unit (tests, O, E, R, range, label), the backtest result, and a short note on whether the ratios are stable enough to use.

**Later:**

2. Layer 2 version 0 for the same five models, using MarketCheck trial calls. Use the search endpoint's built-in statistics to save calls.
3. Join Layers 2 and 3; add Layer 4 for a single plate.
4. Layer 5.
5. Layer 6, the API and the result card widget.
6. Run the tests below, then show a demo to dealers.

## 6. Tests the engine must pass

Set each pass mark before running the test.

1. **Price test:** hold out ads, predict, report error per model.
2. **Deal test:** do "below range" cars delist faster than "above range" cars?
3. **Risk test:** ratios from one year should predict the next year.
4. **Outside check:** does the model ranking roughly agree with owner surveys (Which?, What Car?)?
5. **Mechanic check:** a mechanic reviews 20 recommended and 20 rejected cars.

## 7. Open questions

- MarketCheck: may results be stored, shown publicly and resold in a B2B product? How do they source listings? Is a "sold" price a real sale or the last advertised price? Free calls are stated as 1,000 on one page and 500 on another.
- MOT History API and DVLA API: commercial terms and rate limits.
- How cleanly make and model names match across sources.
- Verdict wording needs a lawyer's review against UK consumer and advertising rules.
- Several figures in the guide come from company analyses and press releases, not peer-reviewed studies. Re-check before quoting to partners.
- Slovenia: price source (Eurotax quote or dealer feeds) and inspection data are not settled.

## 8. Layout and conventions

```
data/raw/        downloaded files, git-ignored
data/processed/  Parquet, git-ignored
src/layers/      one module per layer
src/joins/       name-matching table and join logic
src/api/         FastAPI app (milestone 5)
web/             widget and demo page (milestone 5)
notebooks/       exploration
tests/           unit tests and the validation tests
docs/            this brief, the PDF guide, data-notes.md, decisions.md
config/          all starting values in one place
```

- Suggested stack: Python, DuckDB, LightGBM, FastAPI; Vue for the widget.
- Each layer is a function with typed input and output and its own tests. No layer reads another layer's internals.
- All starting values live in `config/`, not in code.
- Never commit raw data.
- Mark synthetic or example data as such wherever it appears.

# Decisions log

Every change to the brief or to a starting value, with its reason. Newest last.

## 2026-12-26: Layer 3 adjusted to the real DVSA schema

Approved by Kristian after the schema check. Evidence is in `docs/data-notes.md`.

| # | Brief said | Now | Reason |
|---|---|---|---|
| 1 | `serious = 1` if the test recorded a Major or Dangerous defect | `serious = 1` if the test has at least one item with `rfr_type_code` `F` or `P` | The item file has no Major/Dangerous column. `F` and `P` items are the failing defects. To confirm on full data that they all map to Major or Dangerous in the lookup |
| 2 | Cars only | `test_class_id = 4`, stated in every output | No body-type column exists. Class 4 also contains small vans, taxis, ambulances and motor caravans |
| 3 | `serious_core` = brakes, suspension, steering, body and structure, exhaust and emissions; excludes lamps, wipers and washers, tyres, number plates | `serious_core` = top-level groups 20003 Brakes, 20106 Steering, 20218 Suspension, 20310 Body/chassis/structure, 20385 Noise/emissions/leaks. Every other group is non-core | Wipers, washers and number plates are not top-level groups. Whole top-level groups keep the mapping simple and checkable |
| 4 | Item file has a usable dangerous marker | `dangerous_mark` is ignored | Retired on 19 May 2018 |
| 5 | Engine bucket = cylinder capacity rounded to 100 cc | Same, and electric vehicles get the bucket "none" | Cylinder capacity is blank for electric vehicles |
| 6 | Read the user guide for the file format | Follow the real files: comma-delimited, YYYY-MM-DD dates, extra `completed_date` column | Guide v5.1 describes data up to 2023 and does not match the 2024/2025 files |

Also fixed from the schema, no change to the brief: normal tests are `test_type = 'NT'`;
results kept are `P`, `F`, `PRS`; mileage 0 or blank means no reading; `first_use_date`
of `1971-01-01` means unknown and the row is dropped.

## 2026-12-26: three fixes after the checks on the full data

Approved by Kristian. Evidence is in `docs/data-notes.md`, section 8.

| # | Topic | Decision | Reason |
|---|---|---|---|
| 7 | Fuel values outside the code list | `HYBRID ELECTRIC (CLEAN)` is read as `HY`, `ELECTRIC` as `EL` | 783,000 Layer 3 tests carry the full name of these two codes. Without the mapping they form their own wrong fuel groups |
| 8 | Model family | A family is every model name that starts with the family name, minus an exclusion list kept in `src/joins/`. `GR YARIS` and `E-GOLF` stay out for now | Newer cars carry the trim in the model name. An exact match loses 5% to 13% of tests, all from newer cars. Some names that start the same are a different car (`YARIS CROSS`) |
| 9 | Implausible mileage (new starting values, in `config/`) | Drop tests with mileage 0, and tests with 500,000 miles or more | 0 means no reading (0.19% of tests). 99.9% of readings are below 313,603; 4,759 tests are at 500,000 or more; the maximum is 999,999 |

Detail for decision 8, exclusion lists used (in `src/joins/model_families.toml`):
Fiesta `COURIER`, `VAN`; Golf `SV`, `PLUS`, `SPORTSVAN`, `CADDY`; Corsa `VAN`;
Qashqai `+2`; Yaris `CROSS`, `VERSO`. `YARIS GR SPORT` (843 tests) is a trim of the normal
hybrid Yaris and stays in. The separate sports car is named `GR YARIS` and stays out.

Choices made while building Layer 3, not stated in the brief:

- The baseline is computed per year. The 2024 ratios use the 2024 baseline and the 2025
  ratios the 2025 baseline, so the backtest compares two separate calculations.
- Tests with a first-use date after the test date are dropped: 1 test in 2024 and 1 in
  2025. The brief does not name this filter. To confirm with Kristian.
- Not filtered: 153 tests with an age of 100 years or more, from first-use years such as
  1019. They sit in their own cells and do not touch the five families.
- Engine sizes exactly between two buckets round up (1,250 cc goes to 1,300).
- New config values `item_types = ["F", "P"]` and `range_z = 1.96`, so that nothing is
  fixed in code.

Correction to decision 4: `dangerous_mark` is in fact filled on 7.5 million item rows. It is
still not used, because the item type code already identifies failing defects.

## 2026-12-26: Milestone 2, how we use MarketCheck

Decisions 10 to 14, 16 and 17 are Kristian's, made while reviewing the Milestone 2 plan.
Decision 15 waits for his confirmation. Evidence is in `docs/data-notes.md`, section 10.

| # | Topic | Decision | Reason |
|---|---|---|---|
| 10 | Licence questions | We do not contact MarketCheck. Our use follows their public terms as written | Kristian's decision |
| 11 | UK build | A demo for other markets. Not sold and not used commercially in the UK | Kristian's decision. Most of the commercial-use concern falls away |
| 12 | Where ads come from | Every question is fetched live and no answer is saved, on a developer machine too. Building and repeated tests use the free sandbox. Only our own call count is kept on disk. This replaces the first form of this decision, which allowed a local development copy | The terms accepted at sign-up allow an answer in memory for one request only, with no exception for development (`docs/data-notes.md` 10.9). Kristian decided this on 26 December 2026, after reading the terms he initialled |
| 13 | Personal data in ads | Only a fixed list of listing fields is kept in memory. Seller, plate, location, links, photos and seller comments are dropped on arrival | Brief section 2: no personal data |
| 14 | Layer 2 version 1 (trained price model) | Not built on MarketCheck data | Terms sections 4 and 5 forbid a stored dataset and model training. It needs another source |
| 15 | No verdict for imports | Cannot be applied, because the data has no import marker. To confirm with Kristian | Brief section 4, Layer 2 |
| 16 | Trial size (starting values, in `config/`) | 250 calls at most: 10 for names, 20 for 200 sample cars (40 per family, 10 from each of four mileage bands), 200 for the statistics of similar cars, 20 in reserve | Approved plan. The UK Starter plan gives 1,000 free calls once. Used so far: 199 (docs/layer2-milestone2.md) |
| 17 | Language model | Not used in Milestone 2. If used later: only for one-off preparation of name tables, reviewed by a person, never at lookup time | Five families can be matched by hand |

Choices made while building Milestone 2, not stated in the brief:

- No verdict when the ad itself lacks a value the comparison needs. Five reasons: "make,
  model or fuel missing", "no asking price", "registration date missing", "mileage missing",
  "engine size missing". These checks need no call. Source: brief section 2, "show no
  verdict when data is thin".
- A value in an ad that cannot be read (a price that is not a number, a date in another
  format) counts as missing. One odd ad must not stop a run.
- Electric cars are compared without an engine size (`no_engine_fuels` in
  `config/layer2.toml`), as in decision 5.
- The engine bucket is sent as a range in litres, for example 0.95 to 1.049 for the 1,000 cc
  bucket, because the service filters engine size in litres.
- Similar cars are counted with `dedup=true`, so one car advertised on several sites counts
  once. The car itself is among its own similar cars.
- Similar cars include written-off cars. The brief does not exclude them.
- A failed call counts against the call budget, because we do not know whether MarketCheck
  bills failed calls.
- The call budget is a guard for the trial. The deployed app (milestone 5) needs its own
  limit, or it would stop for good after 250 calls.
- Sample ads are the most recently seen ads per family and mileage band (the default order of
  the search), not a random sample. The service documents no random order.
- The trial prints totals only and writes no result file. A rerun on the live service costs
  calls again. A rerun on the sandbox is free.

## 2026-12-27: Milestone 3, model record for an ad and this car's record

Decided by Kristian after the checks in `docs/data-notes.md`, section 11.

| # | Topic | Decision | Reason |
|---|---|---|---|
| 18 | History of one car by number plate | Not built in milestone 3. The rules for reading a history are built now and tested on the anonymous histories in the bulk MOT data, fetched by `vehicle_id`. The source of the plate lookup is chosen later: the official service if registration reopens, else a paid reseller | The official MOT history service takes no new registrations. The rules are the same whatever the source is |
| 19 | More MOT years | Not downloaded now. The rules use the tests that exist in 2024 and 2025. Rules about "recent tests" look at the newest three | 85% of cars have two or more tests in the two years we hold |
| 20 | Hybrid and electric ads | They get no model record yet | Milestone 1 found the hybrid ratios not usable. The two sources also draw the line for hybrids in different places |
| 21 | Warnings that need the ad (mileage mismatch, stale ad, private seller) | The rules are written and tested on made-up data. They are not tested on real data in milestone 3 | They need the ad and the history of the same car, which needs the plate lookup |

Choices made while building Milestone 3, not stated in the brief:

- A history holds normal tests only. Retests are left out, so a failed test and its retest a
  few days later do not count as "two tests in a row".
- A failed normal test that was followed by a passed retest counts as passed. Its defects
  stay visible to the other rules. Without this, 15% of cars showed "the last MOT test
  failed", and 95% of those had passed a retest. To confirm with Kristian.
- The defect texts in the bulk files are fragments, so the reader builds each text from the
  part name, the wording and the position on the car, as the plate lookup does. Without the
  position, a worn front tyre one year and a worn rear tyre the next counted as the same
  advisory. To confirm with Kristian.
- On the same day a passed test counts as later than a failed one.
- The words `corro` and `rust` must stand at the start of a word, so "thrust arm" is not rust.
- A mileage drop counts as a recording error only if every drop in the history looks like
  one. New starting value `unit_ratio_tolerance = 0.03` around the 1.609 of the brief.
- The warnings are measured on a random sample of 50,000 cars from the bulk MOT data,
  repeatable with a seed.
- The wording of the sentences and questions in `config/layer4.toml` is a draft. It needs
  the lawyer's review that the brief asks for.

## 2026-12-27: Milestone 4, cost to own

Decided by Kristian after the checks in `docs/data-notes.md`, section 12.

| # | Topic | Decision | Reason |
|---|---|---|---|
| 22 | Repairs | No amount in pounds. The yearly cost covers value lost, fuel and tax, and is labelled "without repairs and insurance". Beside it the engine shows how often cars of the same age, mileage and fuel record a serious MOT defect, and the figure for this model | No source gives repair costs. The MOT data gives how often defects occur, which is real. This replaces the placeholder table of the brief |
| 23 | Miles per year when the buyer gives none | Petrol 4,900, diesel 6,900, hybrid 7,000 (new starting values, in `config/`) | Medians from our MOT data: the miles between two normal tests 300 to 430 days apart, 27.5 million pairs. The brief had no sourced default |
| 24 | Hybrid and electric cars | Hybrids: the fuel cost is marked unreliable. Electric cars: no cost to own yet | The price source does not separate plug-in hybrids from the others. The brief leaves electric cars for later |
| 25 | Call limit | Raised from 250 to 500 for the milestone 4 trial | 219 calls were used. The plan includes 1,000 free calls |
| 26 | Extra tax for cars with a list price over £40,000 | Not applied | An ad does not show the list price. It concerns few cars of the five families |

Choices made while building Milestone 4, not stated in the brief:

- The cost calculation checks the ad itself before it asks for the older car's price. No
  cost is given for a written-off car, or when make, model, fuel, mileage, registration
  date, engine size, fuel consumption or the needed CO2 value is missing.
- A CO2 value or a fuel consumption of 0 counts as missing.
- A value lost below zero is kept. It means the older cars ask more than this car.
- The mileage is decided once and used for both the fuel cost and the older car.
- The defect rate beside the cost is for petrol and diesel cars only, as the model record
  (decision 20).
- New starting value `litres_per_gallon = 4.54609`, because ads give miles per gallon.

## 2026-12-27: Milestone 5, verdict, interface and result card

Decided by Kristian while reviewing the Milestone 5 plan.

| # | Topic | Decision | Reason |
|---|---|---|---|
| 27 | The history of the car in an ad | Until the lookup by number plate exists, the engine uses a real history of a similar car from the bulk MOT data and treats it as the car's own: same model family, same year of first use, and the last test reading closest at or below the ad's mileage. The same ad always gets the same history. One function is the swap point for the real lookup | The official lookup takes no new registrations. This is local work only |
| 28 | Going live | No demo or deployment for people outside before the real lookup replaces the stand-in of decision 27 | Kristian's condition. A stand-in history shown as real would pin another car's faults on an ad |
| 29 | Interface and page | FastAPI and uvicorn for the interface. The card and demo page are one plain page with Vue loaded from a public address, no build step | Brief section 8. Smallest setup |
| 30 | Search filters in the demo | Model family, budget (asking price up to budget plus 5%), top mileage, miles per year. The other filters of Layer 1 are left out | Brief section 4, Layer 1. Keeps the demo small |
| 31 | Call limit | 100 calls a day, counted per day. It replaces the total of 500 | The total was a trial budget (decision 16). A demo needs a limit that renews |
| 32 | Warnings that need more than the stand-in gives | "Old ad with price cuts" and "open recall" stay off. "The ad's mileage is lower than the last test" cannot fire, by the way the history is picked. "Private seller" comes from the ad | The price source needs an extra paid call for price cuts. Only the real lookup has recalls |

Choices made while building Milestone 5, not stated in the brief:

- "Best overall" among the top picks is the first eligible car in the display order: the best
  verdict, then the lowest yearly cost. The brief does not define it.
- A car can carry more than one top-pick label. "Cheapest to own" and "lowest risk" compare
  cars, so each is given only when at least two eligible cars have the value compared.
- A car whose model records more defects than similar cars gets no top-pick label (brief), and
  a car with any warning is not "lowest risk".
- The engine writes every sentence a buyer reads, from templates in `config/layer6.toml`, and
  sends them per block. The page shows them as they come and adds only headings and labels.
- A car without a stand-in history reads "This car's MOT history is not available", because
  the same state is reached when the ad lacks a mileage or a registration date.
- A price answer with enough similar cars but without its quarter points gives "no price
  verdict" in Layer 2 and "no price for the older car" in Layer 5. Before, it stopped the run.
  That was right for the trial and is wrong for an interface.
- The interface answers a wrong input with HTTP 422 and an unknown family with 400. Inputs
  have upper limits: budget 10,000,000, top mileage 1,000,000, miles per year 200,000.
- The call counter is written in one step and guarded by a lock, so searches at the same time
  cannot pass the daily limit. It is safe inside one running app, not between two programs.
- The price-source settings are chosen with the environment variable `MARKETCHECK_CONFIG`.
  The default is the live service. `config/marketcheck_sandbox.toml` is for building and tests.
- Open for the hardening step before any deployment: while the app runs, another website open
  in the same browser could start searches and use up the daily calls. It cannot read the
  answers. A guard is needed before the app is reachable by others.

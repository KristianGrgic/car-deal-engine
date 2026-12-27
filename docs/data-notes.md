# Data notes: DVSA anonymised MOT bulk data

Checked on 26 December 2026. Sources, all from
`https://edh-dvsa-data-gov-uk-files-prod.s3.eu-west-1.amazonaws.com/`:

1. `mot-testing-data-user-guide-v5.1.odt` (the user guide)
2. The five standalone lookup CSVs and `lookup.zip`
3. The header row and first six data rows of each large 2024 and 2025 archive.
   Read from the first 16 KB of each file. The full files are not downloaded yet.

Status words used below: **confirmed** = seen in a real file. **guide only** = stated in the
user guide, not yet seen in data. **to check** = needs the full data.

## 1. The user guide is out of date

The guide (v5.1) describes data up to 2023. The 2024 and 2025 files differ from it:

| Topic | Guide says | Real 2024/2025 files (confirmed) |
|---|---|---|
| Delimiter | pipe | comma |
| Date format | DD-MM-YYYY | YYYY-MM-DD |
| Header names | "suggested" names such as TESTID | snake_case names, listed below |
| Extra column | none | `completed_date` (UTC timestamp) in both files |
| Defect category in the item file | "added for the 2022 data set" | not present |

Where the two disagree, the real file wins.

## 2. Large files (downloaded 2026-12-26, years 2024 and 2025)

The archives are stored without compression, so download size equals CSV size.
Each archive holds 12 monthly CSV files in one folder.

| Archive | Size | Monthly files |
|---|---|---|
| `dft_test_result_extracts_2025.zip` | 4.84 GB | `dft_test_result_extract_2025MM.csv`, 312 to 475 MB each |
| `dft_test_result_extracts_2024.zip` | 4.80 GB | same pattern, 304 to 475 MB each |
| `dft_test_item_extracts_2025.zip` | 4.36 GB | `dft_test_item_extract_2025MM.csv`, 287 to 442 MB each |
| `dft_test_item_extracts_2024.zip` | 4.33 GB | same pattern, 280 to 450 MB each |

Total 18.33 GB. All four sizes equal the sizes the server reports. The real row counts
are in section 8: about 42.7 million result rows and about 92 million item rows per year.

## 3. Test result file (confirmed header)

`test_id,vehicle_id,test_date,test_class_id,test_type,test_result,test_mileage,postcode_area,make,model,colour,fuel_type,cylinder_capacity,first_use_date,completed_date`

| Column | Meaning | Notes |
|---|---|---|
| `test_id` | Unique id of the test | Key to the item file |
| `vehicle_id` | Anonymised vehicle id, from registration and VIN | Same car keeps its id across tests (guide only) |
| `test_date` | Date of test | YYYY-MM-DD |
| `test_class_id` | Vehicle class | See section 5 |
| `test_type` | Kind of test | See section 5 |
| `test_result` | Outcome | See section 5 |
| `test_mileage` | Odometer reading in miles | 0 or blank means no reading. Kilometre readings are converted to miles from the 2022 data set on (guide only). There is no unit column |
| `postcode_area` | Area of the test station | `XX` = areas with fewer than 5 stations, merged |
| `make`, `model` | From DVSA's vehicle data | `UNCLASSIFIED` when no valid record. Model text looks free-form (sample: `250 EXC TPI 21`). To check for cars |
| `colour` | Colour | Not used |
| `fuel_type` | Two-letter code | See section 5. Blank cylinder capacity seen on an electric vehicle |
| `cylinder_capacity` | Engine size in cc | Blank for electric (confirmed on one row) |
| `first_use_date` | Date of first use | YYYY-MM-DD. `1971-01-01` is a placeholder for "unknown" |
| `completed_date` | Timestamp the test was completed | Not in the guide |

## 4. Test item file (confirmed header)

`test_id,rfr_id,rfr_type_code,mot_test_rfr_location_type_id,dangerous_mark,completed_date`

RfR means "reason for rejection": one defect found in one test.

| Column | Meaning | Notes |
|---|---|---|
| `test_id` | Links to the result file | |
| `rfr_id` | Defect id | Join to `dft_item_detail_extract.csv` on `rfr_id` + `test_class_id` |
| `rfr_type_code` | How the defect was recorded | `F` fail, `P` PRS (failing, fixed within one hour), `A` advisory, `M` minor |
| `mot_test_rfr_location_type_id` | Where on the car | Lookup exists only in `lookup.zip` (`mdr_rfr_location.csv`, 129 rows) |
| `dangerous_mark` | Old tester-chosen marker | Guide: only used up to 19 May 2018. Blank in all 12 sample rows. Not the EU "Dangerous" category |
| `completed_date` | Timestamp | Not in the guide |

There is no Major or Dangerous column in this file. The category belongs to the defect id and
comes from the lookup (section 6).

## 5. Code values (confirmed from the standalone lookup CSVs)

**Test class** (guide only; no lookup file):

| Class | Vehicles |
|---|---|
| 1, 2 | Motorcycles |
| 3 | Light three-wheelers |
| 4 | Cars, and also: motor caravans, private hire vehicles, taxis, ambulances, quadricycles, goods vehicles up to 3,000 kg, some 9 to 12 seat vehicles |
| 5 | Vehicles with 13 or more seats |
| 7 | Goods vehicles 3,000 to 3,500 kg |
| 0 | Pre-computerisation duplicates |

There is no body-type column. Nothing in the data separates a car from a small van or a taxi
inside class 4.

**Test type** (`dft_mdr_test_type_extract.csv`): `NT` Normal Test, `RT` Re-Test,
`PL` Partial Retest Left VTS, `PV` Partial Retest Repaired at VTS, `ES` Statutory Appeal,
`EI` Inverted Appeal (not in the guide).

**Test result** (`dft_mdr_test_outcome_extract.csv`): `P` Passed, `F` Failed,
`PRS` Pass with Rectification at Station, `ABA` Abandoned, `ABR` Aborted,
`ABRVE` Aborted by VE (not in the guide), `R` Refused (not in the guide).

**Fuel type** (`dft_mdr_fuel_type_extract.csv`): `PE` Petrol, `DI` Diesel,
`HY` Hybrid Electric (Clean), `EL` Electric, `ED` Electric Diesel, `LP` LPG, `GB` Gas Bi-Fuel,
`GA` Gas, `GD` Gas Diesel, `CN` CNG, `LN` LNG, `FC` Fuel Cells, `ST` Steam, `OT` Other.
There is no code for plug-in hybrids. The guide warns that hybrids were often recorded with
the wrong fuel before the 2022 data set.

## 6. Defect lookups

Use the standalone CSVs. `lookup.zip` is an older copy (March 2023) with 36 fewer defect ids.

**`dft_item_detail_extract.csv`** (21,105 rows; 4,441 for class 4). Columns:
`rfr_id, test_class_id, test_item_id, minor_item, rfr_deficiency_category, rfr_desc,
rfr_loc_marker, rfr_insp_manual_desc, rfr_advisory_text, test_item_set_section_id`.

- Key: `rfr_id` + `test_class_id`. `rfr_id` is unique inside class 4.
- `rfr_deficiency_category` holds full words, not the codes in the guide:
  `Pre-EU Directive`, `Major`, `Dangerous`, `Minor`. Class 4 counts: 2,511 / 1,205 / 525 / 200.
- A defect id has the same category in every class.
- `test_item_set_section_id` points to the top-level defect group.

**`dft_item_group_extract.csv`** (4,144 rows). Columns:
`test_item_id, test_class_id, parent_id, test_item_set_section_id, item_name`.
A tree. Top-level groups have `parent_id = 0`.

Class 4 has two sets of top-level groups. Old defect ids (before 20 May 2018, all
`Pre-EU Directive`) use group ids 501 to 10000. Current defect ids use group ids from 20000:

| Group id | Name | Major | Dangerous | Minor |
|---|---|---|---|---|
| 20000 | Identification of the vehicle (number plates and VIN) | 11 | 0 | 0 |
| 20003 | Brakes | 245 | 92 | 26 |
| 20106 | Steering | 145 | 117 | 8 |
| 20147 | Visibility (glass, mirrors, bonnet, wipers, washers) | 35 | 2 | 13 |
| 20158 | Lamps, reflectors and electrical equipment | 212 | 11 | 115 |
| 20218 | Suspension | 170 | 169 | 7 |
| 20310 | Body, chassis, structure | 173 | 92 | 17 |
| 20365 | Speedometer and speed limiter | 10 | 0 | 2 |
| 20366 | Seat belts and supplementary restraint systems | 26 | 5 | 0 |
| 20385 | Noise, emissions and leaks | 103 | 11 | 0 |
| 20422 | Buses and coaches supplementary tests | 19 | 2 | 7 |
| 20431 | Seat belt installation check | 24 | 0 | 0 |
| 20448 | Road Wheels | 10 | 11 | 0 |
| 20449 | Tyres | 18 | 13 | 5 |
| 5800 | Items Not Tested (4 current "not tested" ids, marked Major) | 4 | 0 | 0 |

Points that matter for Layer 3:

- "Body, chassis, structure" (20310) also holds: exhaust system, fuel system, transmission,
  engine mounting, bumpers, doors, seats, spare wheel, towbar, boot lid, undertray.
- "Noise, emissions and leaks" (20385) holds: noise suppression, exhaust emissions, fluid leaks.
- Wipers and washers are sub-groups 20156 and 20157 inside Visibility, not their own group.
- Number plates sit with VIN defects inside "Identification of the vehicle".
- There is no corrosion group. Corrosion appears in defect text inside Brakes, Steering,
  Suspension and Body (139 current class 4 defect ids mention it).

## 7. How DVSA counts failure rates (guide)

DVSA's own statistics use Normal tests with result Pass, Fail or PRS only.
Initial failure rate = (Fail + PRS) / total. Defect-group rates count distinct tests with at
least one item of type `F` or `P` in that group.

## 8. Results of the checks on the full files (26 December 2026)

All confirmed on the converted Parquet files. "Layer 3 tests" below means class 4, test type
`NT`, result `P`, `F` or `PRS`.

**File format, found during conversion**

- A quote inside a quoted field is written as `\"` (108 result rows). A backslash in an
  unquoted field is a literal character (for example `MOTORHOME\CAMPER`). No `""` escaping.
- Checked after conversion: 85,365,121 result rows and 184,300,878 item rows, equal to the
  source line counts minus the header rows. 103 rows keep their quote character and 9 rows
  keep their backslash, the same counts as in the raw files.
- Known limit of the converter: a backslash inside a quoted field that is not followed by
  a quote would be dropped without an error (`"G\H"` becomes `GH`). A scan of all 48
  monthly files found no such case, and no backslash at all in the item files. Before
  converting a new data year, scan it for a backslash inside a quoted field.

**Volumes**

| | 2024 | 2025 |
|---|---|---|
| Result rows, all classes | 42,637,055 | 42,728,066 |
| Item rows | 91,827,424 | 92,473,454 |
| Class 4 rows | 40,204,815 | 40,213,008 |
| Class 4 normal tests (`NT`) | 33,314,190 | 33,413,383 |
| Layer 3 tests | 33,111,182 | 33,210,951 |
| of these Pass / Fail / PRS | 23.75 M / 7.55 M / 1.81 M | 24.02 M / 7.45 M / 1.75 M |

- Class 4 test types present: `NT`, `RT`, `EI`, `ES`. `PL` and `PV` do not occur.
- 2025 data ends on 30 December 2025.
- Share of Layer 3 tests with result Fail or PRS: 28.3% in 2024, 27.7% in 2025.

**Defect items**

- Every `F` or `P` item on a Layer 3 test maps to Major or Dangerous, except 251 items whose
  defect id is missing from the lookup. Decision 1 in `decisions.md` holds.
- Advisory (`A`) items use the same defect ids, so they also map to Major or Dangerous in
  the lookup. The lookup category alone does not mark a serious defect. The type code does.
- No `F` or `P` item uses an old (`Pre-EU Directive`) defect id.
- `dangerous_mark` is filled with `D` on 7,485,747 item rows. The guide is wrong that it
  stopped in 2018. Layer 3 does not need it.
- Result against items: in 2024, 6,720 Fail tests and 2,066 PRS tests have no `F` or `P`
  item, and 42 Pass tests have one. In 2025, 15 Pass tests have one. Under 0.03% of tests.

**Fields**

- `fuel_type` holds two values that are not in the lookup: `HYBRID ELECTRIC (CLEAN)`
  (671,675 Layer 3 tests) and `ELECTRIC` (111,184). They are the full names of `HY` and `EL`.
- `test_mileage` is never blank. It is 0 on 0.19% of Layer 3 tests. Among readings above 0:
  median 67,125; 99% below 214,156; 99.9% below 313,603; maximum 999,999.
  Counts: 5,070 below 100 miles; 81,907 from 300,000 to 499,999; 4,759 at 500,000 or more.
- `first_use_date` is `1971-01-01` on 359 Layer 3 tests and later than the test date on 2.
- `cylinder_capacity` is blank on almost all electric vehicles, and also on 7,564 petrol
  and 9,364 diesel tests.
- `make` or `model` is `UNCLASSIFIED` on 128,675 Layer 3 tests.
- One vehicle has more than one normal test in the same year in 4.6% of vehicle-years.

**Model names**

- Older registrations use the plain family name. Newer ones carry the trim in the model
  field, for example `FIESTA ST-LINE EDITION TURBO`.
- Layer 3 tests over both years, exact family name against any name containing it:
  Fiesta 2,629,454 of 2,765,700 (94 names); Golf 1,615,762 of 1,788,986 (133 names);
  Corsa 1,588,270 of 1,830,484 (141 names); Qashqai 1,097,050 of 1,174,199 (32 names);
  Yaris 834,421 of 947,145 (65 names).
- Names containing the family name can be a different car: `YARIS CROSS`, `GR YARIS`, `E-GOLF`.
- Vans are in class 4 in volume: Ford Transit 571,617 and VW Transporter 543,686 tests.

## 9. Original list of checks (now answered in section 8)

- Row counts per year, per class, per test type and per result.
- Whether every item of type `F` or `P` in 2024/2025 maps to category Major or Dangerous.
- Whether tests with result `F` or `PRS` always have at least one `F` or `P` item.
- Whether any 2024/2025 item still uses an old (`Pre-EU Directive`) defect id.
- Whether `dangerous_mark` is ever filled.
- Share of class 4 normal tests with mileage 0 or blank, and the spread of mileage values.
- How model names look for cars (one name per family, or many trim variants).
- How often one vehicle has more than one Normal test in a year.

## 10. MarketCheck UK (read from the public pages on 26 December 2026)

No account exists and no call was made when this was written. Status words in this section:
**docs** = stated on MarketCheck's public pages. **to check** = not stated, the first real
call must show it.

Sources: `https://marketcheck.uk/pricing`, `https://www.marketcheck.com/uk/terms-of-service`
(last updated 5 November 2026), `https://www.marketcheck.com/uk/support/faqs`, and under
`https://docs.marketcheck.com/`: `uk/docs/api/cars/inventory/inventory-search`,
`uk/docs/api/cars/vehicle-listing/car-listing`, `uk/docs/api/cars/inventory/past-inventory-search`,
`docs/get-started/api/quota-and-rate-limits`, `docs/get-started/api/sandbox`.

### 10.1 Terms that shape the build

- Use must be tied to a live query or a user-driven interaction (section 3).
- The data may not be used to create independent or persistent datasets outside the service
  (section 4). No caching, storing or indexing of substantial portions outside normal
  application use, and no systematic extraction into a standalone database (section 5a).
  The terms do not define "substantial" and state no allowance for temporary caching.
- No product that competes with or approximates their data products (section 5b). No
  training of machine-learning models and no derived training data (section 5c).
- Integration into a commercial product may require a separate written enterprise
  agreement. MarketCheck alone decides (section 6).
- MarketCheck may monitor for systematic querying and may suspend or end access without
  notice (section 8). After that, all use of the data must stop.
- Statistics derived from the data are not addressed.

### 10.2 Where the ads come from

- MarketCheck crawls more than 10,000 UK dealer and private-seller websites daily. The docs
  say no aggregator or classified sites; the FAQ lists classified platforms. Unresolved.
- "Sold" ads (the `recents` endpoint, last 90 days) are inferred from an ad disappearing.
  The price is the last advertised price, not a sale price.

### 10.3 Quota and price

- Docs: Free plan, 500 calls a month, 5 requests a second. UK pricing page: Starter, £0 plus
  data fees, 1,000 one-time calls, 25 requests a second. The two pages disagree.
- Price per search call: £0.012 (Starter), £0.008 (Growth, £249 a month), £0.006 (Scale, £599
  a month). The sign-up asks for a card.
- Whether a call with statistics or facets counts as one call: not stated. **To check.**
- Response headers report the limits: `RateLimit-Limit`, `RateLimit-Remaining`,
  `RateLimit-Reset-Time`, `Quota-Limit`, `Quota-Remaining`, `Quota-Reset-Time`, `Retry-After`.

### 10.4 Search request (docs)

`GET https://api.marketcheck.com/v2/search/car/uk/active`. The key travels as the query
parameter `api_key`, so a request address contains the key and must never be printed or logged.

| Parameter | Format | Note |
|---|---|---|
| `make`, `model`, `fuel_type` | text; a comma means "any of these" | Case-insensitive. The docs recommend exact values from facets |
| `variant` | text | `trim` is an alias |
| `engine_size` | litres, for example `2.0` | |
| `engine_size_range` | `min-max`, litres | |
| `year`, `year_range` | model year | Not the registration year |
| `vehicle_registration_date_range` | `YYYYMMDD-YYYYMMDD` | Use this for the registration year |
| `miles_range`, `price_range` | `min-max` | |
| `write_off_category`, `exclude_write_off_category` | `Category A`, `B`, `S`, `N` | |
| `dedup` | boolean | The default is stated as both true and false. Set it explicitly |
| `rows` | default 10, most 50 | Above 50 it silently becomes 10 |
| `start` | offset from 0 | HTTP 422 past the paging limit |
| `sort_by`, `sort_order` | field, `asc` or `desc` | Default without a location: `last_seen` descending. An invalid field silently falls back to the default |
| `stats` | fields separated by commas, for example `price` | With `rows=0` the answer holds statistics and no ads |
| `facets` | `field\|offset\|limit\|min_count`, separated by commas | Limit default 20, most 1,000 |

The search has no `seller_type` filter and no way to exclude a model name.

### 10.5 Search response (docs)

- Top-level keys: `num_found`, `listings`, `facets`, `stats`, `range_facets`.
- The listing fields are documented for the single-listing endpoint. That a search returns
  the same shape is an assumption. **To check.**
- Fields of interest: `id`, `price` (GBP), `miles`, `vehicle_registration_date` ("ISO format",
  exact pattern not stated), `seller_type` (`dealer`, `fsbo`, `auction`), `inventory_type`
  (`new`, `used`), and inside `build`: `make`, `model`, `variant`, `trim`, `fuel_type`
  (examples: `Petrol`, `Diesel`, `Electric`, `Petrol Electric Hybrid`), `transmission`,
  `body_type`, `powertrain_type`, `year` (model year).
- Fields the client keeps in memory (`keep_listing_fields` in `config/marketcheck.toml`):
  `price`, `miles`, `vehicle_registration_date`, `write_off_category` and the whole of `build`.
  Everything else is dropped on arrival. No answer is saved to disk (decision 12).
- Personal or seller data in a listing, none of which we keep: `vehicle_registration_mark`
  (the plate), `dealer` (name, phone, `seller_email`, address), `car_location` (`seller_name`,
  address), `mc_dealership`, `vdp_url` (link to the ad), `media` (photos),
  `extra.seller_comments`, `stock_no`.
- Statistics: `stats.price` holds `count`, `missing`, `min`, `max`, `mean`, `median`, `sum`,
  `stddev`, `sum_of_squares` and `percentiles` (5, 25, 50, 75, 90, 95, 99). How the
  percentiles are keyed (`"25"` or `"25.0"`) is not stated. **To check.**
- Facets: `facets.<field>` is a list of `{"item": ..., "count": ...}`.
- With `rows=0`, `listings` may be an empty list or absent. Not stated.
- Errors: body `{"code": ..., "message": ...}`. 401 bad key. 403 access denied, or a sandbox
  key on the live host. 400 invalid parameter. 422 paging past the limit. 429 with the
  message "API rate limit exceeded" or "Monthly API quota exhausted". Also 500, 502, 503.

Gaps, all **to check** with the first real call:

- The engine size of a listing. The UK listing fields name none. The US docs use
  `build.engine_displacement`, in litres.
- The write-off category of a listing. It is documented only as a filter and a facet.
- How hybrids are named (mild, full, plug-in).
- An import marker does not exist anywhere in the documented fields.

### 10.6 Sandbox (docs)

Host `api.sandbox.marketcheck.com`, keys that start with `mc_test_`, about 90,000 sample UK
listings, 100,000 calls a month, same response format. It needs an account. Its data must
not be shown to users or used for business decisions.

### 10.7 What this changes against the brief

1. The terms forbid a stored set of ads and model training. Layer 2 version 1 cannot be
   built on this source. The price test and the deal test (brief section 6) assume stored
   ads and get harder.
2. No import marker: the "no verdict for imports" rule cannot be applied.
3. A "sold" price is the last advertised price.
4. The number of free calls (500 a month or 1,000 once) stays unresolved until the account shows it.

### 10.8 Seen on the sandbox (26 December 2026, confirmed)

The account exists since 26 December 2026. These facts come from about 20 questions to the
sandbox (sample data, free). Nothing was saved. They are **confirmed** for the sandbox; the
docs say the live service uses the same format.

- Top-level keys: `num_found`, `listings`, plus `stats` or `facets` when asked. With `rows=0`,
  `listings` is present as an empty list.
- Engine size of an ad: `build.engine_size`, in litres, as a number (`1`, `1.2`, `1.6`).
  `build.engine` is a free text such as `1.0 100ps Ecoboost-h E6`.
- `engine_size_range` works with litres and three decimals: `0.95-1.049` gave 83 cars where the
  same question without it gave 99.
- Write-off: `write_off_category` is a top-level field of an ad. It is present only on
  written-off ads. Its values are `S` and `N`, not `Category S`. The filter takes `S` too;
  `Category S` finds nothing.
- `vehicle_registration_date` looks like `2022-11-07T00:00:00.000Z`.
- `price` is missing on some ads (34 of 1,585 Fiestas). `miles` and `price` are whole numbers.
- Statistics: `stats.price.count` and `stats.price.percentiles` with the keys `"5.0"`, `"25.0"`,
  `"50.0"`, `"75.0"`, `"90.0"`, `"95.0"`, `"99.0"`. With no matching car, `count` is 0 and every
  percentile is null.
- Facets: `facets.<field>` is a list of `{"item", "count"}`. Engine size facets are text and
  not uniform (`1.0 L`, `1 L`, `1.20 L`), so the range filter is the safe way to ask.
- Several model names in one question work: `model=Fiesta,Focus` finds the sum of both.
- Model names that contain a family name: `Fiesta`; `Golf`, `Golf SV`, `Golf GTI`, `Golf Plus`,
  `Golf R`, `Golf R32`; `Corsa`; `Qashqai`; `Yaris`, `Yaris Cross`, `GR Yaris`, `Yaris Verso`.
- Fuel names: `Petrol`, `Diesel`, `Petrol Electric Hybrid`, `Electric`. A mild-hybrid Fiesta
  (`Ecbst Hybrid Mhev`) is listed as `Petrol`. An electric Golf is model `Golf` with fuel
  `Electric`; the MOT data calls it `E-GOLF`. Both matter for the join in milestone 3.
- The `powertrain_type` facet is empty. No import marker exists.
- Other fields seen on an ad: `inventory_type` (`used`), `seller_type` (`dealer`),
  `insurance_group`, `is_ulez_compliant`, `co2_emissions`, days-on-market fields, and the seller
  and plate fields listed in 10.5.
- Both keys are 40 characters of letters, digits, `_` and `-`. The live key starts with
  `mc_live`, the sandbox key with `mc_test`.

### 10.9 The terms accepted at sign-up (developer terms)

Kristian created the account on 26 December 2026 and initialled four highlighted terms. The
account is governed by the developer terms at `https://developers.marketcheck.com/terms`
("Last updated Oct 20, 2026", Delaware law; the confirmation email names terms version
2026-08-09.1). They are stricter than the UK website terms summarised in 10.1.

| Topic | What the developer terms say | Section |
|---|---|---|
| Keeping answers | Only in memory, for one end-user request ("typically seconds"). Not reused for a later request, not kept across a restart. No offline copy, mirror, snapshot, derivative database or historical archive | 5.1.4, 7.1, 7.2 |
| Logs | The minimum needed for billing checks, audit logs and customer support may be stored | 7.3 |
| Development or testing | No exception is stated | |
| Derived data | We own no "derivative aggregate, index, ranking". A "derivative database" is forbidden. A single verdict shown to a user is not addressed | 4.1, 5.1.4 |
| Showing data | Allowed within our own applications to our own end users. Attribution "Data powered by MarketCheck" on request | 3.2, 8.1 |
| Models | No training, fine-tuning, evaluation, embeddings or vector stores without a separate agreement. Using an answer in the moment is allowed | 5.1.2, 6 |
| Resale and sharing | No resale, sharing or passing on of the data or the keys. One subscription is for one customer's own applications | 5.1.1 |
| Competing products | No product that competes with MarketCheck. The examples include "automotive-pricing products" | 5.1.3 |
| Free tier | 500 calls a month, "solely for evaluation and development", not as a production source. The UK pricing page still says 1,000 one-time calls | Acceptable Use Policy 2.3 |
| Audit | MarketCheck may audit our use, caching included. After a material breach we pay the audit cost, up to $25,000 | 14 |
| Ending | We must delete remaining MarketCheck data | 9.3 |
| Sandbox | Not mentioned in the terms | |

Sign-up answers that were recommended (to confirm with Kristian which ones he chose):
business category "Fintech or SaaS product", use "Consumer-facing website or app", volume
"Under 500 calls / month". Spending caps are recorded but not enforced yet, so our own call
limit is the only working guard.

### 10.10 First live calls (26 December 2026): the account has no UK access yet

- Two live calls to `/v2/search/car/uk/active` were refused: HTTP 403, "This API endpoint is
  not accessible within your subscribed package". The first asked for model names, the second
  was a plain search with one row. Both count against our own limit (2 of 250). Nothing was saved.
- The same questions work on the sandbox with the sandbox key.
- Reading of MarketCheck's pages, not confirmed by them: the account is on the North America
  free tier (500 calls a month). UK data has its own plan, "Starter": £0 a month plus data fees,
  1,000 free calls once, then £0.012 per search call, 25 requests a second, "All UK API
  endpoints". The pages do not say how an existing account adds the UK plan. The UK plan
  buttons lead to `https://developers.marketcheck.com/uk/sign-up`.
- The terms (1.4) forbid extra accounts made to get around free-tier limits. So the plan
  setting in the dashboard is the first place to look, not a second account.
- UK billing as stated: data fees are billed monthly, usage over £250 triggers early billing,
  every successful billable call is charged. Usage alerts do not block calls.
- 27 December 2026: Kristian unsubscribed from the North America Free plan and subscribed to
  the UK Starter plan (pay as you go, 1,000 free calls once). Subscribing while the Free plan
  was active failed with an internal error on their side. New keys were created. UK access
  works since then.
- The five model-name calls on the live service returned the same model names as the sandbox,
  so `src/joins/ad_names.toml` is confirmed. The live service holds roughly six times as many
  ads as the sandbox.
- `write_off_category` is filled on live ads too: 7 of the 200 sample ads of the trial had one.
- The trial result is in `docs/layer2-milestone2.md`.

## 11. Preparing milestone 3 (checked on 27 December 2026)

### 11.1 MOT History API (one car by number plate)

Read from `https://documentation.history.mot.api.gov.uk/mot-history-api/` (version 1.10).
No account exists. Status words: **docs** = stated there, **not stated** = the pages do not say.

- **Registration is closed.** The register page says: "You cannot currently register for the
  MOT history API. We'll update this page when you can register again. You can continue to use
  the MOT history API if you are already registered." Confirmed on the page itself.
- Access (docs): OAuth 2.0 client credentials plus an `X-API-Key` header. Base address
  `https://history.mot.api.gov.uk`. A key that is not used for 90 days is revoked. Client
  secrets expire every 2 years.
- Limits (docs): 500,000 requests a day, 15 a second on average, bursts of 10. Above that the
  answer is HTTP 429, and a key over the daily quota is restricted for 24 hours.
- The path for one car by plate and the exact shape of that answer could not be read. The
  fields below are documented for the bulk files of the same service and may differ.
  - Vehicle: `registration`, `make`, `model`, `fuelType`, `engineSize`, `firstUsedDate`,
    `registrationDate`, `manufactureDate`, `primaryColour`, `motTests`.
  - Test: `completedDate`, `expiryDate`, `testResult` (`PASSED`, `FAILED`), `odometerValue`
    (text), `odometerUnit` (`MI`, `KM`; one example shows `mi`), `odometerResultType` (`READ`,
    `NO_ODOMETER`), `motTestNumber`, `dataSource`, `defects`.
  - Defect: `type` (`DANGEROUS`, `MAJOR`, `MINOR`, `ADVISORY`, `PRS`), `text`, `dangerous`.
  - Tests are not sorted for us. Northern Ireland tests carry no defects.
- Not stated: the field for an outstanding recall, the answer for a car without a test, the
  cost, a test environment, and any terms on commercial use, storing or showing the data.
- Other providers found by a web search, terms and prices not checked: UK Vehicle Data (a
  licensed reseller, MOT history in its price list) and openapi.com (a UK MOT check from €0.08
  per lookup). Scraper services that wrap the DVSA website are excluded, as before.

### 11.2 What the bulk MOT data we hold can stand in for

- The bulk data has no number plate, so it cannot answer "the history of this ad". It does
  hold real histories per anonymous `vehicle_id`.
- Normal tests per car in 2024 and 2025 (class 4): 1 test 14.8%, 2 tests 77.8%, 3 tests 6.6%,
  4 or more 0.8%, of 34,473,614 cars. So 85% of cars have at least two tests to compare.
- Defect texts come from `rfr_desc` and `rfr_advisory_text` in the defect lookup (section 6),
  and the defect group from `test_item_set_section_id`.

### 11.3 How the two name systems fit (for the join of the price layer and the MOT layer)

- Layer 3 has 30 model units with a score for 2025: 28 petrol or diesel, 2 hybrid.
- Fuel names: MarketCheck `Petrol`, `Diesel`, `Petrol Electric Hybrid`, `Electric` against
  the MOT codes `PE`, `DI`, `HY`, `EL`.
- Seen on the sandbox, cars registered 2020 or later:
  - Qashqai 1.3, a mild hybrid, is listed as `Petrol`. The MOT data records the same car type
    partly as `PE` (82,676 tests in 2025) and partly as `HY` (52,935 tests).
  - Qashqai `Petrol Electric Hybrid` is the 1.5 only. Yaris hybrids are 1.5.
  - Golf `Petrol Electric Hybrid` covers 1.4 and 1.5.
  - Fiesta mild hybrids are `Petrol`, and the MOT data has almost no hybrid Fiesta (553 tests).
- So fuel names agree for petrol and diesel cars. For hybrids the two sources draw the line
  in different places, on top of the limit from milestone 1 that hybrid ratios are not usable.
- Engine sizes in ads follow the real capacity, not the badge. On the sandbox a Corsa diesel
  is 1.2 in 42 of 50 ads (the 1,248 cc engine sold as "1.3") and a Fiesta petrol is 1.2 in 279
  ads against 1.3 in one (the 1,242 cc engine sold as "1.25"). So the ad's size rounded to
  100 cc lands in the same engine bucket as the MOT capacity. The few ads with the badge size
  get "too few MOT tests for this model and engine".

### 11.4 Found while building milestone 3

- The location names of defects are in `data/raw/dvsa-docs/lookup/mdr_rfr_location.csv`, the
  unpacked copy of a member of `lookup.zip`. A new setup must unpack the zip into that folder
  before `src/ingest/mot_histories.py` runs.
- Retests: only the type `RT` occurs for class 4 in 2024 and 2025. The partial retests `PL`
  and `PV` do not.
- Item type codes in the files are only `F`, `P`, `A` and `M`.
- Counted with the Layer 3 test filters, cars by number of normal tests are 14.9%, 78.5%, 6.0%
  and 0.6% of 34,459,668 cars. The figures in 11.2 were counted without the result filter.
- 3,067 of the 4,441 class 4 defect ids have no advisory wording, and no advisory on a class 4
  normal test uses one of them.
- The result of milestone 3 is in `docs/layer4-milestone3.md`.

## 12. Preparing milestone 4, cost to own (checked on 27 December 2026)

- **Fuel consumption is in the ad.** On 500 sandbox ads of the five families, `build.combined_mpg`
  is filled for 98.4%, `build.performance_co2` for 93.6%, the top-level `co2_emissions` for
  99.0% and `build.euro_status` for 99.4%. So the official fuel consumption files are not needed.
  Their download page could not be read anyway, and their figures are "at the user's own risk".
- **Vehicle tax**, 12-month single payment, from `https://www.gov.uk/vehicle-tax-rate-tables`
  (the linked rate sheet says "from 1 April 2026"):
  - Registered on or after 1 April 2017: £200 a year from the second year, the same for petrol,
    diesel, hybrid and electric. Cars with a list price over £40,000 (electric: £50,000) pay
    £440 more for five years. An ad does not show the list price.
  - Registered 1 March 2001 to 31 March 2017, by CO2 in g/km: up to 100 £20; 101 to 110 £20;
    111 to 120 £35; 121 to 130 £170; 131 to 140 £200; 141 to 150 £225; 151 to 165 £275;
    166 to 175 £325; 176 to 185 £360; 186 to 200 £410; 201 to 225 £445; 226 to 255 £760;
    over 255 £790. Cars over 225 registered before 23 March 2006 pay the 201 to 225 rate.
  - Registered before 1 March 2001: £230 up to 1,549 cc, £375 above.
  - No diesel surcharge and no hybrid discount on these yearly rates.
- **Fuel prices**, weekly government figures, Open Government Licence
  (`https://www.gov.uk/government/statistics/weekly-road-fuel-prices`): week of 21 December
  2026, unleaded 148.3p a litre, diesel 181.7p a litre.
- **Electricity**, Ofgem price cap: 26.32p per kWh until 31 December 2026, 32.69p from
  1 January 2027. The brief leaves electric cars for later.
- **Hybrids:** the price source does not separate mild, full and plug-in hybrids (the
  `powertrain_type` facet is empty). The brief says plug-in fuel costs are unreliable.
- **Future value** needs one more question to the price source per car: the prices of the
  same model when it is older and has more miles.
- Seen on the sandbox and on live ads: `build.combined_mpg` is a decimal number and
  `build.performance_co2` a whole number. The client keeps `build`, so both reach the
  calculation. The top-level `co2_emissions` is not kept.
- The result of milestone 4 is in `docs/layer5-milestone4.md`.

## 13. Milestone 5 (27 December 2026)

- The histories of the five model families are extracted once into
  `data/processed/layer4/family_histories.parquet` (not in git): 4,372,754 cars, 8,456,902
  tests, 167 MB, built in 48 seconds with `.venv/bin/python -m src.ingest.mot_histories --build`.
  A lookup for one ad takes about 10 milliseconds.
- A search through the interface takes about 9 to 11 seconds for 10 cars, because the
  questions to the price source go out one after another.
- On the live service, 4 of 20 ads in two searches carried a write-off category.
- The sandbox returned what looks like the same ad twice in one result, in spite of
  `dedup=true`. Not seen on the live service so far.
- The result of milestone 5 is in `docs/layer6-milestone5.md`.

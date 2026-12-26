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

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

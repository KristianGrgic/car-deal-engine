# Milestone 1 result: MOT defect record versus similar cars

Run on 26 December 2026 on the full DVSA data for 2024 and 2025. All numbers are real data.
Vehicles are MOT test class 4: cars, and also small vans, taxis, ambulances and motor caravans.

## Answer

The ratios separate models clearly and are stable from 2024 to 2025. They are usable for
petrol and diesel model units. They are not yet usable for hybrids. Three limits below
must be settled before a ratio is shown to a buyer.

## How one ratio is made

Example: Volkswagen Golf, petrol, 2.0 litre, 2024.

1. The unit had 93,111 normal MOT tests.
2. Each test is placed in a cell: age in years, mileage band of 20,000 miles, fuel.
   Each cell has a baseline rate: the share of all vehicles in that cell whose test
   recorded a serious defect in a core group (brakes, steering, suspension, body and
   structure, noise, emissions and leaks).
3. Expected (E) = the sum of the baseline rates of the unit's own tests = 15,456.
   This is the number of serious tests we would see if this Golf behaved like similar cars.
4. Observed (O) = the unit's serious tests = 9,380.
5. Ratio R = O / E = 0.61. This Golf records about 39% fewer serious defects than
   cars of the same age, mileage and fuel.
6. Range = R × exp(± 1.96 / √O) = 0.59 to 0.62. It shows how much R could move by chance.

Labels (starting values): "fewer" when R ≤ 0.8, "more" when R ≥ 1.25, otherwise "same",
and only when the range does not cross 1.0. No score below 20,000 tests or 100 serious tests.

## Volumes

| | 2024 | 2025 |
|---|---|---|
| Tests counted for the baseline (all models) | 33,044,771 | 33,148,086 |
| Tests in the five families | 4,255,775 | 4,188,540 |
| Model units in the five families | 234 | 231 |
| Model units with a score | 29 | 30 |
| Tests in the scored units | 4,082,743 | 4,018,628 |

A model unit is make + family + fuel + engine size rounded to 100 cc. Most units are tiny
(odd engine sizes, typing errors). The scored units hold 96% of the tests.

## Result table

Fuel codes: PE petrol, DI diesel, HY hybrid. O and E are for 2024.

| Model unit | Tests 2024 | O | E | R 2024 | Range 2024 | Label 2024 | Tests 2025 | R 2025 | Range 2025 | Label 2025 |
|---|---|---|---|---|---|---|---|---|---|---|
| Ford Fiesta DI 1400 | 64,167 | 21,803 | 18,244 | 1.20 | 1.18 to 1.21 | same | 55,250 | 1.19 | 1.18 to 1.21 | same |
| Ford Fiesta DI 1500 | 55,804 | 13,578 | 9,068 | 1.50 | 1.47 to 1.52 | more | 54,622 | 1.39 | 1.36 to 1.41 | more |
| Ford Fiesta DI 1600 | 59,086 | 19,482 | 15,483 | 1.26 | 1.24 to 1.28 | more | 54,288 | 1.24 | 1.23 to 1.26 | same |
| Ford Fiesta PE 1000 | 471,057 | 53,964 | 49,736 | 1.09 | 1.08 to 1.09 | same | 484,432 | 1.03 | 1.02 to 1.04 | same |
| Ford Fiesta PE 1100 | 43,280 | 1,972 | 2,856 | 0.69 | 0.66 to 0.72 | fewer | 44,538 | 0.66 | 0.63 to 0.68 | fewer |
| Ford Fiesta PE 1200 | 425,104 | 106,089 | 94,833 | 1.12 | 1.11 to 1.13 | same | 400,013 | 1.11 | 1.11 to 1.12 | same |
| Ford Fiesta PE 1400 | 174,515 | 48,032 | 47,126 | 1.02 | 1.01 to 1.03 | same | 159,005 | 1.02 | 1.01 to 1.03 | same |
| Ford Fiesta PE 1600 | 81,567 | 19,393 | 17,761 | 1.09 | 1.08 to 1.11 | same | 77,331 | 1.08 | 1.06 to 1.09 | same |
| Nissan Qashqai DI 1500 | 212,934 | 57,500 | 37,922 | 1.52 | 1.50 to 1.53 | more | 204,688 | 1.54 | 1.52 to 1.55 | more |
| Nissan Qashqai DI 1600 | 50,713 | 12,053 | 8,646 | 1.39 | 1.37 to 1.42 | more | 49,811 | 1.47 | 1.44 to 1.49 | more |
| Nissan Qashqai HY 1300 | 14,490 | 416 | 163 | 2.55 | 2.32 to 2.81 | no score | 52,935 | 2.55 | 2.44 to 2.67 | more |
| Nissan Qashqai PE 1200 | 97,176 | 11,947 | 12,023 | 0.99 | 0.98 to 1.01 | same | 96,407 | 1.08 | 1.06 to 1.10 | same |
| Nissan Qashqai PE 1300 | 83,314 | 3,459 | 3,378 | 1.02 | 0.99 to 1.06 | same | 82,676 | 1.12 | 1.09 to 1.15 | same |
| Nissan Qashqai PE 1600 | 83,278 | 27,936 | 21,055 | 1.33 | 1.31 to 1.34 | more | 79,779 | 1.31 | 1.30 to 1.33 | more |
| Toyota Yaris DI 1400 | 22,038 | 5,367 | 6,118 | 0.88 | 0.85 to 0.90 | same | 20,133 | 0.91 | 0.89 to 0.94 | same |
| Toyota Yaris HY 1500 | 116,075 | 5,487 | 3,865 | 1.42 | 1.38 to 1.46 | more | 137,329 | 1.44 | 1.41 to 1.48 | more |
| Toyota Yaris PE 1000 | 57,774 | 14,637 | 15,259 | 0.96 | 0.94 to 0.97 | same | 50,833 | 1.00 | 0.99 to 1.02 | same |
| Toyota Yaris PE 1300 | 217,324 | 36,472 | 48,768 | 0.75 | 0.74 to 0.76 | fewer | 208,964 | 0.82 | 0.82 to 0.83 | same |
| Toyota Yaris PE 1500 | 41,699 | 2,198 | 2,723 | 0.81 | 0.77 to 0.84 | same | 41,294 | 0.85 | 0.82 to 0.88 | same |
| Vauxhall Corsa DI 1200 | 66,216 | 18,400 | 15,562 | 1.18 | 1.17 to 1.20 | same | 57,313 | 1.21 | 1.19 to 1.23 | same |
| Vauxhall Corsa PE 1000 | 56,343 | 16,758 | 12,444 | 1.35 | 1.33 to 1.37 | more | 49,210 | 1.38 | 1.36 to 1.40 | more |
| Vauxhall Corsa PE 1200 | 369,363 | 88,552 | 70,334 | 1.26 | 1.25 to 1.27 | more | 367,889 | 1.28 | 1.27 to 1.29 | more |
| Vauxhall Corsa PE 1400 | 410,789 | 83,024 | 61,333 | 1.35 | 1.34 to 1.36 | more | 396,689 | 1.44 | 1.43 to 1.45 | more |
| Volkswagen Golf DI 1600 | 181,725 | 31,130 | 36,992 | 0.84 | 0.83 to 0.85 | same | 173,185 | 0.86 | 0.85 to 0.87 | same |
| Volkswagen Golf DI 1900 | 65,909 | 22,805 | 21,718 | 1.05 | 1.04 to 1.06 | same | 53,626 | 1.06 | 1.04 to 1.07 | same |
| Volkswagen Golf DI 2000 | 180,407 | 31,681 | 38,791 | 0.82 | 0.81 to 0.83 | same | 172,221 | 0.80 | 0.79 to 0.81 | fewer |
| Volkswagen Golf PE 1400 | 175,187 | 26,409 | 34,938 | 0.76 | 0.75 to 0.77 | fewer | 169,982 | 0.75 | 0.74 to 0.76 | fewer |
| Volkswagen Golf PE 1500 | 78,257 | 2,233 | 3,916 | 0.57 | 0.55 to 0.59 | fewer | 90,356 | 0.60 | 0.58 to 0.62 | fewer |
| Volkswagen Golf PE 1600 | 48,531 | 15,967 | 15,316 | 1.04 | 1.03 to 1.06 | same | 41,271 | 1.07 | 1.05 to 1.09 | same |
| Volkswagen Golf PE 2000 | 93,111 | 9,380 | 15,456 | 0.61 | 0.59 to 0.62 | fewer | 92,558 | 0.57 | 0.56 to 0.58 | fewer |

Whole-make ratios (all models of the make): Toyota 0.84 and 0.86, Volkswagen 0.97 and 0.97,
Ford 1.03 and 1.01, Vauxhall 1.21 and 1.24, Nissan 1.26 and 1.27 (2024 and 2025).

The full tables, including the ratio for all defect groups, are in
`data/processed/layer3/units.parquet` and `baseline.parquet` (not in git).
Rebuild them with `.venv/bin/python -m src.layers.layer3_model_risk`.

## Backtest

Each year uses its own baseline, so the two years are computed separately.

- 29 units have a score in both years.
- Spearman rank correlation of R between 2024 and 2025: **0.977**. This compares the
  order of the units, from lowest to highest ratio. 1.0 means the same order in both years.
- The median change in R is 0.03. The largest is 0.11 (Fiesta diesel 1.5).
- 3 of 29 units change label. All three sit on a limit: 1.26 to 1.24, 0.75 to 0.82,
  0.82 to 0.80.

## Is it stable enough to use?

Yes for the order of petrol and diesel units, with these limits.

1. **The stability is partly built in.** Mostly the same vehicles are tested in both years.
   The backtest shows the ratios are not noise. It does not show that a ratio predicts
   the future of a car bought today. A stricter test would follow each vehicle from one
   year to the next (the data has a vehicle id) or compare with owner surveys (test 4 in
   the brief).
2. **Hybrids are not comparable yet.** "Similar cars" for a hybrid are other hybrids, and
   that group is dominated by Toyota full hybrids with low defect rates. The Qashqai
   hybrid (a mild hybrid) scores 2.55 and the Yaris hybrid 1.42. The Yaris hybrid is also
   about 15% of its own comparison group, so it is partly compared with itself. The fuel
   code does not separate mild, full and plug-in hybrids.
3. **Labels flip at the limits.** With this many tests the range is very narrow, so a
   label depends only on the fixed limits 0.8 and 1.25. A unit at 0.81 and one at 0.79 get
   different labels. A buffer zone or showing the number would avoid this.
4. **The small-sample correction does nothing here.** `k = 50` moves no scored ratio by
   more than 0.08, and only for the Qashqai hybrid. It matters only for units far below
   the 20,000-test minimum, which get no score anyway.
5. **The lower limit of 5,000 tests was not tested.** 14 units in 2024 and 13 in 2025 have
   5,000 to 19,999 tests. The brief asks whether 5,000 is enough. Open.
6. **Core and all-groups ratios can disagree.** Fiesta petrol 1.1 scores 0.69 on core
   groups and 1.00 on all groups. Lamps, tyres and visibility defects make the difference.
   Both numbers should be shown together, as the brief says.

Known biases from the brief still apply: taxi and fleet use, survivorship at very high
mileage, and no data before the first MOT at three years. Vans in class 4 are part of
the baseline.

## Not built in Milestone 1

- The ratio per defect group and per age band (Layer 3, step 12).
- Any model family other than the five.

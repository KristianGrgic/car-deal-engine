# Milestone 3 result: model record for an ad, and this car's record

Run on 27 December 2026. The history numbers are real data: 50,000 cars drawn at random from
the anonymous DVSA MOT files for 2024 and 2025 (test class 4, normal tests). The join numbers
come from 200 live ads of the price source; nothing from that source was saved.

## Answer

Both parts work. The join gives 92% of the sample ads the MOT record of their model. The
history rules give 76% of real cars the status "clean", 13% "minor concerns" and 11%
"flags". The lookup of one car by number plate is not built, because the official service
takes no new registrations (docs/decisions.md, decision 18). So no real ad has a full
verdict yet: price and history of the same car cannot be joined without the plate lookup.

## Part 1: the MOT record of the model in an ad

`src/joins/model_record.py`. Example: an ad for a Ford Fiesta, petrol, 1.0 litre is matched
to the model unit FORD FIESTA, petrol, 1,000 cc. Its 2025 record: ratio 1.03, "about the
same", from 484,432 tests. A ratio of 1.0 means the model records serious defects as often as
similar cars of the same age and mileage (docs/layer3-milestone1.md).

200 live sample ads, 40 per family, as in the Milestone 2 trial:

| Result | Ads | Share |
|---|---|---|
| Model record found | 184 | 92% |
| No record: hybrid or electric (decision 20) | 16 | 8% |
| No record: model not covered, engine size missing, too few tests | 0 | 0% |

Labels of the 184 records: 88 "about the same", 61 "more defects than similar cars", 35 "fewer
defects than similar cars". Per family: Fiesta 40, Golf 39, Corsa 39, Qashqai 38, Yaris 28.

Ads carry the real engine size, not the badge: a Corsa diesel sold as "1.3" is listed as 1.2,
which is the bucket of its 1,248 cc in the MOT data.

## Part 2: this car's record

`src/layers/layer4_car_record.py` holds the rules, `config/layer4.toml` the points, limits
and texts. `src/ingest/mot_histories.py` reads real histories by the anonymous `vehicle_id`.
Reproduce with: `.venv/bin/python -m src.ingest.mot_histories` (about 3 seconds).

### How one record is made

The numbers in this example are invented.

- March 2024: 61,200 miles, passed, advisory "Coil spring corroded (Offside Rear)".
- March 2025: 58,900 miles, passed, the same advisory.

The mileage fell by 2,300, which is 1,000 or more: `mileage_drop`, 3 points. The advisory
mentions corrosion: `corrosion_advisory`, 2 points. It appears at two tests in a row:
`repeated_advisory`, 2 points. Total 7 points. One 3-point warning is enough for the status
"flags". Each warning comes with one sentence and one question for the seller.

### Result on 50,000 real cars

| Status | Cars | Share |
|---|---|---|
| Clean (0 or 1 point) | 38,017 | 76.0% |
| Minor concerns (2 points) | 6,560 | 13.1% |
| Flags (3 points or more, or one 3-point warning) | 5,423 | 10.8% |

Two other random samples give 75.3% and 76.0% clean, 11.2% and 11.0% flags.

| Warning | Points | Cars | Share |
|---|---|---|---|
| Corrosion noted as an advisory in a recent test | 2 | 7,715 | 15.4% |
| The same advisory at two tests in a row | 2 | 6,106 | 12.2% |
| Five or more advisories at the last test | 1 | 3,930 | 7.9% |
| A serious defect that mentions corrosion in a recent test | 3 | 1,592 | 3.2% |
| The last test failed on brakes, steering, suspension or structure, and no pass followed | 2 | 483 | 1.0% |
| More than 18 months between two tests | 1 | 124 | 0.2% |
| A mileage drop of 1,000 miles or more | 3 | 62 | 0.1% |
| A mileage drop that looks like a recording error | 1 | 11 | 0.02% |

Cars by number of normal tests in the two years: one test 15.2%, two 78.2%, three 6.0%, four
or more 0.6%.

Not measured, because they need the ad, a recall record or both: mileage mismatch, open
recall, stale ad, private seller. Their rules are tested on made-up data only.

### Two changes that the first real run forced

1. A failed test that was followed by a passed retest counts as passed. Before, 15.3% of cars
   showed "the last MOT test failed", and 95% of those had passed a retest. Now it is 1.0%.
2. Each defect text is built from the part name, the wording and the position on the car.
   Before, a worn front tyre one year and a worn rear tyre the next counted as the same
   advisory: 17.7% of cars. Now it is 12.2%.

Together they moved "clean" from 64.7% to 76.0%.

## Open points in the rules, to decide

The rules follow the brief. On real data three of them fire in cases a buyer would not call a
warning sign.

1. **Two tests a few days apart.** A car fails, comes back two days later as a new normal
   test and passes. The same advisory is on both, so "the same advisory twice" fires. 418 of
   the 6,106 cars with that warning have it only from tests less than 90 days apart.
2. **Notes that are not faults.** "Child seat fitted, belt could not be inspected" in two
   years counts as a repeated advisory. Up to 215 cars have the warning only from this group
   of general notes. The group also holds real faults, so it cannot be dropped as a whole.
3. **Typing errors in a mileage reading.** The recording-error rule compares two readings a
   year apart, and a year of driving hides the pattern. In a 1-in-50 sample of all cars, 990
   drops were found and 116 were classed as recording errors, 113 of them unit switches.
   A one-digit typing error is almost never recognised and costs the full 3 points.

Also open: "corroded, covered in grease or other material" is one standard advisory and may
be used for a pipe that is only greasy; it counts as a corrosion advisory. And the part name
of a tyre defect is only "Condition" or "Tread depth".

## Limits

- No plate lookup, so no history for the car of a real ad, and no full verdict yet.
- Two years of data: most cars have two tests. "The last three tests" is three for 7% of cars.
- The share for "last test failed" is slightly high at the end of the data: a car that
  failed in late December 2025 may have a retest in January 2026, which we do not hold.
- Hybrid and electric ads get no model record.
- The wording of the sentences and questions is a draft and needs the legal review that the
  brief asks for.
- Points and limits are the starting values of the brief. None was tuned.

## Calls

20 live calls for the join measurement. 219 of our 250 calls are used. All were inside the
1,000 free calls of the plan.

## Not built in Milestone 3

- The lookup of one car's history by number plate (decision 18).
- A full verdict for an ad from price and record together. That is Layer 6, milestone 5.
- The detail outputs of Layer 3, step 12.

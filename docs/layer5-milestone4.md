# Milestone 4 result: cost to own

Run on 27 December 2026 on 100 live ads of the price source. The numbers below are our own
counts and amounts from that one run. No ad and no answer was saved (docs/decisions.md,
decision 12), so the run cannot be repeated on the same cars.

## Answer

The calculation works and gives a yearly cost for 52 of 100 sample cars. The cost covers
value lost, fuel and tax. It leaves out repairs and insurance, and must be labelled so
(decision 22). The main gap is the future value: for 38 cars too few ads exist for the same
model three years older. For the repair side the engine can say, for 91 of 100 ads, how often
similar cars record a serious MOT defect.

## How one yearly cost is made

The numbers in this example are invented.

A Ford Fiesta, petrol, 1.0 litre, registered June 2019, 42,000 miles, asks £8,995. The ad
gives 50 miles per gallon. The buyer drives 7,000 miles a year and keeps the car 3 years.

1. **Value lost.** The same model three years older (registered 2015 to 2017) with 63,000
   miles (53,000 to 73,000) asks £5,400, £5,800 and £6,300 at the quarter points.
   (8,995 − 5,800) / 3 = £1,065 a year.
2. **Fuel.** 7,000 miles at 50 miles per gallon is 140 gallons, or 636 litres. Real driving
   uses about 20% more: 764 litres. At 148.3p a litre that is £1,133 a year.
3. **Tax.** Registered after 1 April 2017: £200 a year.
4. **Total.** 1,065 + 1,133 + 200 = £2,398 a year. With the higher future value (£6,300) it
   is £2,231, with the lower (£5,400) £2,531.

When the buyer gives no mileage, the default is the median from our MOT data: petrol 4,900,
diesel 6,900, hybrid 7,000 miles a year (decision 23).

## The sample

100 ads: 20 per family (Fiesta, Golf, Corsa, Qashqai, Yaris), 5 from each of four mileage
bands, the most recently seen ads in each band. The default mileage was used for every car.

## Result

| | Cars |
|---|---|
| Sample ads | 100 |
| With a yearly cost | 52 |
| No price for the older car | 38 |
| Fuel consumption missing in the ad | 6 |
| CO2 value missing in the ad | 3 |
| Fuel not covered yet (electric) | 1 |

The yearly cost of the 52 cars, in pounds:

| Part | A quarter are below | Middle | A quarter are above |
|---|---|---|---|
| Value lost | 334 | 675 | 1,040 |
| Fuel | 719 | 787 | 862 |
| Tax | 170 | 200 | 200 |
| Total | 1,249 | 1,663 | 2,012 |
| High figure minus low figure | 334 | 467 | 562 |

| Family | Cars | With a cost | Middle yearly cost |
|---|---|---|---|
| Fiesta | 20 | 11 | £1,603 |
| Golf | 20 | 8 | £2,011 |
| Corsa | 20 | 14 | £1,250 |
| Qashqai | 20 | 10 | £1,854 |
| Yaris | 20 | 9 | £1,387 |

By fuel, the middle car: petrol £1,489, diesel £1,835, hybrid £1,875 (4 hybrids, fuel part
marked unreliable).

Tax amounts among the 52 cars: £200 for 34, £20 for 6, £35 for 6, £170 for 5, £225 for 1.

Where the older car had a price, the engine found 47, 91 and 191 similar older cars at the
quarter points.

### The repair side, as a chance

For 91 of the 100 ads the engine knows how often cars of the same fuel, age and mileage band
record a serious defect on brakes, steering, suspension, structure or emissions at an MOT
test. At the quarter points: 8.8%, 19.3% and 27.4% of tests. With the model's own ratio
applied: 8.3%, 18.6% and 28.0%. Hybrid and electric ads get no such figure (decision 20).

## What the numbers say

1. **The future value is the weak part.** 38 of 100 cars get no cost because too few ads
   exist for the same model three years older with more miles. It hits older cars most: a
   12-year-old car would need 15-year-old ads to compare with.
2. **Fuel is the largest part for most of these cars.** They are small and cheap and drive
   few miles, so they lose little value per year.
3. **The range is wide.** The high figure is about £470 above the low one for the middle car,
   a quarter of the total. It comes only from the spread of the future value.
4. **For 2 cars the older model asks more than the car itself**, so the value lost is
   negative. The amount is kept as it is. It marks a car that is cheap for its kind.
5. **The ad carries what the calculation needs.** 93 of 100 ads had the fuel consumption and
   88 the CO2 value, as numbers.

## Limits

- One run, 100 cars, five families, default mileage for all.
- The future value assumes that today's older cars show what this car will be worth. Nobody
  knows prices three years ahead.
- No repairs and no insurance. The total is too low for every car by those amounts. It is
  fit for comparing similar cars, not as an absolute budget.
- Asking prices, not sale prices, on both ends of the value lost.
- Hybrids: the fuel cost is unreliable, because plug-in hybrids cannot be told apart.
- Electric cars get no cost yet.
- The extra tax for cars with a list price over £40,000 is not applied (decision 26).
- Fuel prices and tax rates are fixed values in `config/layer5.toml` with their date.

## Calls and cost

110 calls for this trial: 20 for the sample ads and 90 for older cars. 329 of our 500 calls
are used, all inside the 1,000 free calls of the plan. In the demo, each car shown needs one
more call for its future value, £0.012.

## Not built in Milestone 4

- A repair amount in pounds (decision 22).
- A command in the repo for this trial. It ran from a one-off script.
- The wiring of the cost into a result for an ad. That is Layer 6, milestone 5.

# Milestone 2 result: fair price from similar cars

Run on 27 December 2026 on the live MarketCheck UK service. The numbers below are our own
counts from that one run. No ad, no price of a single car and no answer from MarketCheck was
saved (docs/decisions.md, decision 12). The run cannot be repeated on the same cars.

## Answer

Version 0 works on live data. It gave a verdict for 115 of 200 sample cars (57.5%), and the
verdicts split roughly as the method predicts. Similar cars are plentiful: half of the cars had
100 or more. The main reason for "no verdict" is not too few similar cars but prices that
spread more than the limit allows. Three starting values deserve a decision before the layer
is shown to a buyer.

## How one verdict is made

The numbers in this example are invented.

A Ford Fiesta, petrol, 1.0 litre, registered in 2019, 42,000 miles, asks £8,995.

1. Similar cars: Ford Fiesta, petrol, engine 0.95 to 1.049 litres, registered 2018 to 2020,
   32,000 to 52,000 miles. The service finds 61 of them.
2. Their prices, sorted: the car a quarter of the way up asks £8,200 (P25), the middle one
   £8,800 (P50, the median), the one three quarters of the way up £9,400 (P75).
3. £8,995 lies between £8,200 and £9,400, so the verdict is "inside".
4. The gap to the median is (8,995 − 8,800) / 8,800 = 2%. "Unusually cheap" starts at −15%,
   here £7,480 or less.
5. No verdict would be given with fewer than 20 similar cars, or if the spread
   (9,400 − 8,200) / 8,800 = 0.14 were above 0.25.

## The sample

200 ads: 40 per family (Fiesta, Golf, Corsa, Qashqai, Yaris), 10 from each of four mileage
bands (0 to 29,999; 30,000 to 59,999; 60,000 to 99,999; 100,000 to 200,000). They are the most
recently seen ads in each band, not a random sample. By fuel: 147 petrol, 37 diesel, 15 petrol
electric hybrid, 1 electric.

## Result

| | Cars | Share |
|---|---|---|
| Sample cars | 200 | |
| With a verdict | 115 | 57.5% of sample cars |
| Below the range | 38 | 33.0% of verdicts |
| Inside the range | 55 | 47.8% of verdicts |
| Above the range | 22 | 19.1% of verdicts |
| Unusually cheap | 15 | 13.0% of verdicts |

| Reason for no verdict | Cars | Share of sample cars |
|---|---|---|
| Prices of similar cars are too spread out | 37 | 18.5% |
| Fewer than 20 similar cars | 21 | 10.5% |
| Older than 15 years | 16 | 8.0% |
| Write-off | 7 | 3.5% |
| Price outside £1,500 to £50,000 | 2 | 1.0% |
| Registration date missing | 1 | 0.5% |
| No asking price | 1 | 0.5% |

| Family | Cars | Verdicts | Too spread out | Too few similar | Other reasons |
|---|---|---|---|---|---|
| Fiesta | 40 | 17 | 11 | 6 | 6 |
| Golf | 40 | 22 | 10 | 3 | 5 |
| Corsa | 40 | 25 | 8 | 5 | 2 |
| Qashqai | 40 | 26 | 7 | 3 | 4 |
| Yaris | 40 | 25 | 1 | 4 | 10 |

### How many similar cars there are

173 cars reached the question to the service. The other 27 failed a check on the ad itself.

| Similar cars found | Cars | Share |
|---|---|---|
| 1 to 4 | 6 | 3.5% |
| 5 to 9 | 4 | 2.3% |
| 10 to 19 | 11 | 6.4% |
| 20 to 49 | 32 | 18.5% |
| 50 to 99 | 34 | 19.7% |
| 100 or more | 86 | 49.7% |

### How far the prices of similar cars spread

Spread = (P75 − P25) / P50, for the 152 cars with at least 20 similar cars.

| Spread | Cars | Share |
|---|---|---|
| Up to 0.15 | 37 | 24.3% |
| 0.15 to 0.25 | 78 | 51.3% |
| 0.25 to 0.35 | 30 | 19.7% |
| Over 0.35 | 7 | 4.6% |

### What other limits would give

Computed in the same run from the same answers, with no extra call. Cars with a verdict, out
of 200:

| At least this many similar cars | Spread up to 0.25 | 0.30 | 0.35 | 0.50 |
|---|---|---|---|---|
| 5 | 121 | 147 | 156 | 167 |
| 10 | 119 | 145 | 154 | 163 |
| 15 | 119 | 144 | 153 | 162 |
| 20 (current) | 115 (current) | 139 | 145 | 152 |
| 30 | 106 | 128 | 134 | 138 |
| 50 | 97 | 113 | 118 | 120 |

Unusually cheap, with the current limits otherwise: 34 cars at −10%, 15 at −15% (current),
8 at −20%, 8 at −25%.

## What the numbers say

1. **The method behaves as expected.** The range is built from quarter points, so about a
   quarter of cars should fall below it, half inside and a quarter above. We got 33%, 48% and
   19%. With 115 verdicts each share can be off by about 8 points by chance, so the tilt
   towards "below" may be chance. It may also come from the sample: we judged the most
   recently seen ads. We cannot tell which from one run.
2. **"Similar" is not too narrow.** 88% of the cars that reached the question had 20 or more
   similar cars, and half had 100 or more. Lowering the minimum from 20 to 10 adds 4 verdicts.
3. **The spread limit is the real brake.** 37 cars had enough similar cars but a spread above
   0.25. Raising the limit to 0.30 would give 24 more verdicts (139, or 70%). The price of
   that: a wider range says less about a car that is "inside".
4. **The Fiesta spreads most** (11 of 40). One engine size covers very different trims there,
   and manual and automatic cars are mixed. A narrower definition of "similar", for example
   with the gearbox, may cut the spread. That needs a new run, because the questions change.
5. **One verdict in eight is "unusually cheap".** At −20% it would be one in fourteen.
6. **Write-offs are caught.** 7 of 200 ads carried a write-off category and got no verdict.

## Limits

- One run, 200 cars, five families. The shares carry the chance error named above.
- The sample is the most recently seen ads, not a random draw.
- Each sample car is among its own similar cars.
- Similar cars include written-off cars, which pull the range down a little.
- The run shows that verdicts come out and look plausible. It cannot show that a verdict is
  right, because we have no sale prices.
- Mild hybrids are listed as petrol by the service, and an electric Golf is model "Golf" with
  fuel "Electric". Both matter when this layer is joined with the MOT layer (milestone 3).
- The "no verdict for imports" rule of the brief is not applied, because the data has no
  import marker (decision 15).

## Calls and cost

199 of our 250 calls are used: 2 refused before the UK plan was active, 5 for the model names,
192 for the trial (20 for the sample cars, 172 for the statistics; two cars shared one
question). The UK Starter plan includes 1,000 free calls once, so the run cost nothing. After
the free calls a search call costs £0.012.

## Not built in Milestone 2

- Version 1, the trained price model. The terms of the data source forbid it (decision 14).
- A stored result per car. Nothing from the service is saved, so single cars cannot be
  looked at after the run.
- A comparison of settings inside the trial command. The "what other limits would give"
  table above came from a one-off script, not from the repo.

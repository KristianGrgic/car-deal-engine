// Faked answers of /api/search, built from the first card of a real answer that you saved before.
// Set REAL_ANSWER to that file. It is not kept in the repo, because it holds ad data: delete it after the run.
// The sentences copy the templates in config/layer6.toml. The page shows them as they come.
import { readFileSync } from "node:fs";
const real = JSON.parse(readFileSync(process.env.REAL_ANSWER));
const n = (x) => x.toLocaleString("en-GB", { maximumFractionDigits: 0 });
const flag = (name, sentence, question) => ({ name, sentence, question });
const rust = flag("structural_corrosion", "A recent MOT test recorded a serious defect that mentions corrosion or rust.", "Was the corrosion repaired, and is there an invoice?");
const err = flag("mileage_recording_error", "The mileage at one MOT test was lower than at the test before. It looks like a recording error, such as kilometres in place of miles or one wrong digit.", "Can you show service records that confirm the mileage?");
const gap = flag("test_gap", "There was a gap of more than 18 months between two MOT tests.", "Was the car off the road during that time?");

function card({ verdict, picks = [], car = {}, price = {}, model = {}, flags = [], status, cost = {} }) {
  const c = structuredClone(real.cars[0]);
  c.verdict = verdict; c.top_picks = picks;
  Object.assign(c.car, car);
  const p = Object.assign(c.price, price);
  p.sentences = [`Compared with ${n(p.n_similar)} similar cars, the asking price of £${n(p.asking)} is ${p.position} the range of £${n(p.p25)} to £${n(p.p75)}.`];
  if (p.unusually_cheap) p.sentences.push(`It is priced ${n((1 - p.asking / p.p50) * 100)}% below the middle of similar cars. Ask why it is this cheap.`);
  const m = Object.assign(c.model_risk, model);
  m.sentences = [`This model's MOT defect record: ${m.label} (ratio ${m.ratio.toFixed(2)}, from ${n(m.tests)} MOT tests). A ratio of 1.00 means the same as similar cars, and lower is better.`,
    `Cars of this age, mileage and fuel record a serious defect at ${n(m.defect_rate * 100)} of 100 MOT tests.`];
  c.record = { status: status ?? (flags.length ? "flags" : "clean"), points: flags.length * 2, flags,
    sentences: [status === "unknown" ? "This car's MOT history is not available."
      : flags.length === 0 ? "This car's record shows no warning signs."
      : flags.length === 1 ? "This car's record shows 1 warning sign." : `This car's record shows ${flags.length} warning signs.`] };
  const k = Object.assign(c.cost_per_year, cost);
  k.sentences = [`It costs about £${n(k.mid)} a year to own, between £${n(k.low)} and £${n(k.high)}, without repairs and insurance.` + (k.fuel_unreliable ? " The fuel part is unreliable for hybrids." : ""),
    `Based on ${n(k.miles_per_year)} miles a year, over ${k.years} years.`];
  c.reasons = [c.price, c.model_risk, c.record, c.cost_per_year].flatMap((b) => b.sentences);
  return c;
}
// A reason in place of the values of a block.
const noCost = (reason) => ({ mid: null, low: null, high: null, years: null, value_lost: null, fuel: null, tax: null, miles_per_year: null, no_cost_reason: reason, sentences: [`No yearly cost: ${reason}.`] });
function missing(sentences) {
  const c = structuredClone(real.cars[0]);
  c.verdict = "Not enough data"; c.top_picks = [];
  Object.assign(c.car, { registered: null, fuel: null, engine_litres: null, miles: null });
  c.price = { asking: null, p25: null, p50: null, p75: null, position: null, n_similar: null, unusually_cheap: false, no_verdict_reason: "engine size missing", sentences: sentences ? ["No price verdict: engine size missing."] : [] };
  c.model_risk = { ratio: null, label: null, tests: null, defect_rate: null, no_record_reason: "engine size missing", sentences: sentences ? ["No MOT record for this model: engine size missing."] : [] };
  c.record = { status: "unknown", points: 0, flags: [], sentences: sentences ? ["This car's MOT history is not available."] : [] };
  c.cost_per_year = { ...noCost("engine size missing"), fuel_unreliable: false };
  if (!sentences) c.cost_per_year.sentences = [];
  c.reasons = [];
  return c;
}
const nothing = missing(false);

export const cards = [
  card({ verdict: "Strong candidate", picks: ["best overall", "cheapest to own", "lowest risk"], price: { position: "below", asking: 5495 } }),
  card({ verdict: "Strong candidate", price: { position: "below", asking: 3295, p25: 4800, p50: 5400, p75: 6100, n_similar: 1234, unusually_cheap: true }, flags: [gap], status: "minor concerns", model: { ratio: 0.6, label: "fewer defects than similar cars" } }),
  card({ verdict: "Check carefully", price: { position: "below", asking: 5495 }, flags: [rust, err, gap] }),
  card({ verdict: "Risky at this price", flags: [rust], model: { ratio: 1.5, label: "more defects than similar cars" } }),
  card({ verdict: "Skip", car: { miles: 112345 }, price: { position: "above", asking: 12495 }, flags: [rust, err, gap] }),
  card({ verdict: "Fair deal", picks: ["cheapest to own"], car: { make: "Toyota", model: "Yaris", fuel: "Petrol Electric Hybrid", engine_litres: 1.5 }, cost: { fuel_unreliable: true, value_lost: -200, fuel: 631.2, tax: 20, mid: 451.2, low: 284.1, high: 622.9 } }),
  { ...card({ verdict: "Fair deal" }), cost_per_year: { ...noCost("no price for the older car"), fuel_unreliable: false } },
  missing(true),
  nothing,
];
export const answer = (change = {}) => ({ ...real, cars: cards, ...change });
// Replaces fetch in the page for the next search only. status 0 = the request fails.
export const fakeNext = (p, body, { status = 200, delay = 400 } = {}) => p.js(`(()=>{const real=window.fetch;window.fetch=async(u,...a)=>{if(!String(u).startsWith("/api/search"))return real(u,...a);window.fetch=real;await new Promise(r=>setTimeout(r,${delay}));if(!${status})throw new TypeError("Failed to fetch");return new Response(${JSON.stringify(JSON.stringify(body))},{status:${status},headers:{"content-type":"application/json"}})}})()`);

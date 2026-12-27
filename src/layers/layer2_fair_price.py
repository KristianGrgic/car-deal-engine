"""Layer 2, version 0: fair price from similar cars.

Says whether an asking price is below, inside or above the range that similar cars are
advertised for. Nothing is predicted. When the data is thin there is no verdict, only a reason.
Definitions: docs/PROJECT_BRIEF.md section 4 and docs/decisions.md. Starting values:
config/layer2.toml.

The trial run applies this to a sample of real ads. It calls the paid price source.
Run from the repo root: .venv/bin/python -m src.layers.layer2_fair_price
"""

import argparse
import math
import tomllib
from collections import Counter
from collections.abc import Callable, Iterator
from datetime import date
from functools import partial
from pathlib import Path
from typing import Any, NamedTuple

from src.ingest import marketcheck

Search = Callable[[dict[str, Any]], dict[str, Any]]  # params in, answer out


class Car(NamedTuple):
    make: str | None
    model: str | None
    fuel: str | None
    engine_litres: float | None
    registered: date | None
    miles: int | None
    price: float | None
    write_off: str | None


class PriceVerdict(NamedTuple):
    position: str | None  # "below", "inside" or "above"; None when there is no verdict
    no_verdict_reason: str | None  # None when there is a verdict
    asking: float | None
    p25: float | None = None
    p50: float | None = None
    p75: float | None = None
    gap: float | None = None  # (asking - p50) / p50
    n_similar: int | None = None
    unusually_cheap: bool = False


class TrialRow(NamedTuple):
    family: str
    car: Car
    verdict: PriceVerdict


def car_from_listing(listing: dict[str, Any]) -> Car:
    """The car in one ad of the price source. A missing or unreadable value becomes None."""
    build = listing.get("build") or {}
    miles = _number(listing.get("miles"))
    return Car(
        make=build.get("make"),
        model=build.get("model"),
        fuel=build.get("fuel_type"),
        # The names engine_size and write_off_category are assumptions (docs/data-notes.md, section 10.5).
        engine_litres=_number(build.get("engine_size")),
        registered=_date(listing.get("vehicle_registration_date")),
        miles=None if miles is None else int(miles),
        price=_number(listing.get("price")),
        write_off=listing.get("write_off_category"),
    )


def _number(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _date(value: Any) -> date | None:
    """The date at the start of a text, written as YYYY-MM-DD."""
    try:
        return date.strptime(str(value)[:10], "%Y-%m-%d")
    except ValueError:
        return None


def similar_cars_query(car: Car, config: dict[str, Any]) -> dict[str, Any]:
    """Search params for the price statistics of similar cars. Needs a registration date and mileage."""
    similar = config["similar"]
    year, years, miles = car.registered.year, similar["year_window"], similar["mileage_window"]
    params = {
        "make": car.make,
        "model": car.model,
        "fuel_type": car.fuel,
        "vehicle_registration_date_range": f"{year - years}0101-{year + years}1231",
        "miles_range": f"{max(car.miles - miles, 0)}-{car.miles + miles}",
        "rows": 0,
        "stats": "price",
        "dedup": "true",
    }
    if car.engine_litres:
        width = similar["engine_bucket_cc"]
        half = width // 2
        # Exact halves round up, as in Layer 3: 1250 cc becomes 1300. Python's round() does not do this.
        bucket = (round(car.engine_litres * 1000) + half) // width * width
        params["engine_size_range"] = f"{(bucket - half) / 1000}-{(bucket + half - 1) / 1000}"
    return params


def fair_price(car: Car, search: Search, today: date, config: dict[str, Any]) -> PriceVerdict:
    """Compare the asking price with the quartiles of similar cars. Makes one call at most."""
    reason = _reason_before_call(car, today, config)
    if reason:
        return PriceVerdict(None, reason, car.price)

    limits = config["no_verdict"]
    stats = search(similar_cars_query(car, config))["stats"]["price"]
    count = stats["count"]
    if count < limits["min_similar"]:
        reason = f"fewer than {limits['min_similar']} similar cars"
        return PriceVerdict(None, reason, car.price, n_similar=count)

    # The keys may be "25" or "25.0".
    percentiles = {float(key): value for key, value in (stats.get("percentiles") or {}).items()}
    p25, p50, p75 = percentiles.get(25), percentiles.get(50), percentiles.get(75)
    if None in (p25, p50, p75):
        return PriceVerdict(None, "price statistics not available", car.price, n_similar=count)
    if (p75 - p25) / p50 > limits["max_spread"]:
        reason = "prices of similar cars are too spread out"
        return PriceVerdict(None, reason, car.price, p25, p50, p75, n_similar=count)

    gap = (car.price - p50) / p50
    position = "below" if car.price < p25 else "above" if car.price > p75 else "inside"
    unusually_cheap = gap <= config["verdict"]["unusually_cheap_gap"]
    return PriceVerdict(position, None, car.price, p25, p50, p75, gap, count, unusually_cheap)


def _reason_before_call(car: Car, today: date, config: dict[str, Any]) -> str | None:
    """The first reason for no verdict that the ad alone shows, or None."""
    limits = config["no_verdict"]
    if not (car.make and car.model and car.fuel):
        return "make, model or fuel missing"
    if car.price is None or car.price <= 0:
        return "no asking price"
    if car.write_off:
        return "write-off"
    if not limits["min_price"] <= car.price <= limits["max_price"]:
        return "price outside the covered range"
    if car.registered is None:
        return "registration date missing"
    birthday_to_come = (today.month, today.day) < (car.registered.month, car.registered.day)
    if today.year - car.registered.year - birthday_to_come > limits["max_age_years"]:
        return f"older than {limits['max_age_years']} years"
    if car.miles is None:
        return "mileage missing"
    if not car.engine_litres and car.fuel not in config["similar"]["no_engine_fuels"]:
        return "engine size missing"
    return None


def run_trial(
    families: list[dict[str, Any]], search: Search, today: date, config: dict[str, Any]
) -> Iterator[TrialRow]:
    """Fetch sample ads per family and mileage band, and give each one a price verdict.

    Yields each car as soon as it is judged, so a failed call does not lose the cars before it.
    """
    for entry in families:
        for low, high in config["trial"]["mileage_bands"]:
            answer = search({
                "make": entry["make"],
                "model": ",".join(entry["models"]),
                "miles_range": f"{low}-{high}",
                "rows": config["trial"]["rows_per_call"],
                "dedup": "true",
            })
            for listing in answer.get("listings") or []:
                car = car_from_listing(listing)
                yield TrialRow(entry["family"], car, fair_price(car, search, today, config))


def print_summary(
    rows: list[TrialRow], families: list[dict[str, Any]], calls: int, max_calls: int
) -> None:
    def line(label: str, count: int, total: int) -> None:
        print(f"{label:<45}{count:>6,}{f'{count / total:.1%}' if total else '-':>8}")

    verdicts = [row.verdict for row in rows if row.verdict.position]
    positions = Counter(verdict.position for verdict in verdicts)
    reasons = Counter(row.verdict.no_verdict_reason for row in rows if not row.verdict.position)

    print("Fair price from similar cars, trial run\n")
    print(f"{'Sample cars':<45}{len(rows):>6,}")
    line("With a verdict", len(verdicts), len(rows))

    print("\nVerdicts (share of verdicts)")
    for position in ("below", "inside", "above"):
        line(position, positions[position], len(verdicts))
    line("unusually cheap", sum(verdict.unusually_cheap for verdict in verdicts), len(verdicts))

    print("\nNo verdict (share of sample cars)")
    for reason, count in reasons.most_common():
        line(reason, count, len(rows))

    print("\nPer family")
    for entry in families:
        cars = [row for row in rows if row.family == entry["family"]]
        with_verdict = sum(row.verdict.position is not None for row in cars)
        print(f"{entry['family']:<20}{len(cars):>6,} cars{with_verdict:>6,} verdicts")

    print(f"\nCalls used: {calls} of {max_calls}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=Path("config/layer2.toml"))
    parser.add_argument("--marketcheck-config", type=Path, default=Path("config/marketcheck.toml"))
    parser.add_argument("--ad-names", type=Path, default=Path("src/joins/ad_names.toml"))
    args = parser.parse_args()
    config, mc_config, ad_names = (
        tomllib.loads(path.read_text()) for path in (args.config, args.marketcheck_config, args.ad_names)
    )
    api_key = marketcheck.read_api_key(mc_config["api_key_name"])
    search = partial(marketcheck.search, config=mc_config, api_key=api_key)

    rows = []
    try:
        for row in run_trial(ad_names["families"], search, date.today(), config):
            rows.append(row)
    except marketcheck.MarketCheckError as error:
        print(f"Stopped early: {error}")
    calls = marketcheck.calls_made(mc_config)
    print_summary(rows, ad_names["families"], calls, mc_config["max_calls_per_day"])


if __name__ == "__main__":
    main()

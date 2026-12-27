"""One search through all parts of the engine: ads in, result cards out.

Asks the price source for ads of one model family and judges each ad with Layers 2 to 6. Until
the lookup by number plate exists, the history of a similar car stands in for the car's own
(docs/decisions.md, decision 27). Nothing is written to disk here. Starting values: config/api.toml.
"""

import tomllib
from datetime import date
from pathlib import Path
from typing import Any, NamedTuple

from src.ingest.marketcheck import MarketCheckError, calls_made
from src.ingest.mot_histories import FamilyHistories, history_for, load_family_histories
from src.joins.model_record import ModelRecord, defect_rate, load_baseline, load_units, model_record
from src.layers.layer2_fair_price import Car, Search, car_from_listing, fair_price
from src.layers.layer4_car_record import Ad, car_record
from src.layers.layer5_cost_to_own import cost_to_own
from src.layers.layer6_rank_explain import Result, build_result, rank


class Engine(NamedTuple):
    """Everything a search needs, loaded once at start."""

    config: dict[str, Any]  # config/api.toml
    marketcheck: dict[str, Any]
    layer2: dict[str, Any]
    layer3: dict[str, Any]
    layer4: dict[str, Any]
    layer5: dict[str, Any]
    layer6: dict[str, Any]
    names: dict[str, Any]
    units: dict[tuple[str, str, int | None], ModelRecord]
    baseline: dict[tuple[str, int, int], float]
    histories: FamilyHistories


def load_engine(marketcheck_config_path: Path) -> Engine:
    def read(path: str | Path) -> dict[str, Any]:
        return tomllib.loads(Path(path).read_text())

    config = read("config/api.toml")
    paths = config["paths"]
    return Engine(
        config=config,
        marketcheck=read(marketcheck_config_path),
        layer2=read("config/layer2.toml"),
        layer3=read("config/layer3.toml"),
        layer4=read("config/layer4.toml"),
        layer5=read("config/layer5.toml"),
        layer6=read("config/layer6.toml"),
        names=read(paths["ad_names"]),
        units=load_units(Path(paths["units"])),
        baseline=load_baseline(Path(paths["baseline"])),
        histories=load_family_histories(Path(paths["family_histories"])),
    )


def search_cars(
    engine: Engine,
    search: Search,
    today: date,
    family: str,
    budget: float,
    max_miles: int,
    miles_per_year: int | None,
) -> dict[str, Any]:
    """The judged and ranked ads of one model family, ready for JSON.

    A failed call or the daily limit stops the search. The cars finished before it are kept.
    """
    entry = next(entry for entry in engine.names["families"] if entry["family"] == family)
    results: list[Result] = []
    stopped_early = None
    try:
        answer = search({
            "make": entry["make"],
            "model": ",".join(entry["models"]),
            "price_range": f"0-{round(budget * (1 + engine.config['budget_margin']))}",
            "miles_range": f"0-{max_miles}",
            "rows": engine.config["rows"],
            "dedup": "true",
        })
        for listing in answer.get("listings") or []:
            results.append(_judge(engine, search, today, family, listing, miles_per_year))
    except MarketCheckError as error:
        stopped_early = str(error)

    return {
        "family": family,
        "cars": [result._asdict() for result in rank(results, engine.layer6)],
        "calls_today": calls_made(engine.marketcheck),
        "max_calls_per_day": engine.marketcheck["max_calls_per_day"],
        "stopped_early": stopped_early,
    }


def _judge(
    engine: Engine,
    search: Search,
    today: date,
    family: str,
    listing: dict[str, Any],
    miles_per_year: int | None,
) -> Result:
    """The result for one ad. Makes two calls at most."""
    names, layer3 = engine.names, engine.layer3
    car = car_from_listing(listing)
    build = listing.get("build") or {}
    seller_type = listing.get("seller_type")
    private_seller = seller_type in engine.config["private_seller_types"] if seller_type else None
    # A cursor per ad: searches run in threads, and threads cannot share one connection.
    tests = history_for(engine.histories.cursor(), family, car.registered, car.miles)
    return build_result(
        car=_car_block(car),
        price=fair_price(car, search, today, engine.layer2),
        record=car_record(tests, Ad(car.miles, None, None, private_seller), None, engine.layer4),
        model=model_record(
            car.make, car.model, car.fuel, car.engine_litres, names, engine.units,
            layer3["groups"]["engine_bucket_cc"],
        ),
        defect_rate=defect_rate(
            car.fuel, car.registered, car.miles, today, names, engine.baseline, layer3["groups"]
        ),
        cost=cost_to_own(
            car, build.get("performance_co2"), build.get("combined_mpg"), search, miles_per_year,
            engine.layer5, engine.layer2,
        ),
        years=engine.layer5["holding_years"],
        config=engine.layer6,
    )


def _car_block(car: Car) -> dict[str, Any]:
    return {
        "make": car.make,
        "model": car.model,
        "fuel": car.fuel,
        "engine_litres": car.engine_litres,
        "registered": car.registered and car.registered.isoformat(),
        "miles": car.miles,
    }

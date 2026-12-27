"""Layer 5: what a car costs to keep, per year.

Adds up the value the car loses, its fuel and its vehicle tax, with a low and a high figure.
Repairs and insurance are not part of the cost, because there is no data on them. When a value
is missing there is no cost, only a reason.
Definitions: docs/PROJECT_BRIEF.md section 4 and docs/decisions.md, decisions 22 to 26. Starting
values: config/layer5.toml.
"""

from datetime import date
from typing import Any, NamedTuple

from src.layers.layer2_fair_price import Car, Search, similar_cars_query


class CostToOwn(NamedTuple):
    """All amounts are pounds per year. They are None when there is no cost."""

    per_year: float | None  # value lost + fuel + tax
    low: float | None  # with the higher future value (P75)
    high: float | None  # with the lower future value (P25)
    value_lost: float | None  # with P50; negative when the older car costs more
    fuel: float | None
    tax: float | None
    miles_per_year: int | None  # the figure used
    fuel_unreliable: bool = False
    no_cost_reason: str | None = None  # None when there is a cost


def cost_to_own(
    car: Car,
    co2: Any,
    mpg: Any,
    search: Search,
    miles_per_year: int | None,
    config: dict[str, Any],
    layer2_config: dict[str, Any],
) -> CostToOwn:
    """Yearly cost of the car. Makes one call at most.

    `co2` and `mpg` are the values as the ad gives them. Without `miles_per_year` the default for
    the car's fuel is used.
    """
    if miles_per_year is None:
        miles_per_year = config["miles_per_year"].get(car.fuel)

    def no_cost(reason: str) -> CostToOwn:
        return CostToOwn(None, None, None, None, None, None, miles_per_year, no_cost_reason=reason)

    reason = _reason_before_call(car, co2, mpg, config)
    if reason:
        return no_cost(reason)
    future = _future_prices(car, search, miles_per_year, config, layer2_config)
    if future is None:
        return no_cost("no price for the older car")

    # A higher future value means a lower cost.
    high, middle, low = ((car.price - value) / config["holding_years"] for value in future)
    pounds_per_litre = config["fuel_prices"][config["fuels"][car.fuel]] / 100
    litres = miles_per_year * config["litres_per_gallon"] / mpg * config["real_world_uplift"]
    fuel = litres * pounds_per_litre
    tax = _yearly_tax(car, co2, config["tax"])
    return CostToOwn(
        per_year=middle + fuel + tax,
        low=low + fuel + tax,
        high=high + fuel + tax,
        value_lost=middle,
        fuel=fuel,
        tax=tax,
        miles_per_year=miles_per_year,
        fuel_unreliable=car.fuel in config["unreliable_fuels"],
    )


def _reason_before_call(car: Car, co2: Any, mpg: Any, config: dict[str, Any]) -> str | None:
    """The first reason for no cost that the ad alone shows, or None."""
    tax = config["tax"]
    if not (car.make and car.model and car.fuel):
        return "make, model or fuel missing"
    if car.price is None or car.price <= 0:
        return "no asking price"
    if car.write_off:  # its price holds the discount, the prices of the older cars do not
        return "write-off"
    if car.registered is None:
        return "registration date missing"
    if car.miles is None:
        return "mileage missing"
    if car.fuel not in config["fuels"]:
        return "fuel not covered yet"
    if not car.engine_litres:
        return "engine size missing"
    if not _above_zero(mpg):
        return "fuel consumption missing"
    if tax["co2_bands_from"] <= car.registered < tax["flat_rate_from"] and not _above_zero(co2):
        return "CO2 value missing"
    return None


def _above_zero(value: Any) -> bool:
    return isinstance(value, (int, float)) and value > 0  # NaN is not above 0


def _future_prices(
    car: Car, search: Search, miles_per_year: int, config: dict[str, Any], layer2_config: dict[str, Any]
) -> tuple[float, float, float] | None:
    """P25, P50 and P75 of today's prices for the same model, older by the holding period.

    None when there are too few similar cars or no percentiles. Makes one call.
    """
    years = config["holding_years"]
    older_car = car._replace(
        registered=_years_earlier(car.registered, years), miles=car.miles + years * miles_per_year
    )
    stats = search(similar_cars_query(older_car, layer2_config))["stats"]["price"]
    if stats["count"] < layer2_config["no_verdict"]["min_similar"]:
        return None
    # The keys may be "25" or "25.0".
    percentiles = {float(key): value for key, value in (stats.get("percentiles") or {}).items()}
    prices = percentiles.get(25), percentiles.get(50), percentiles.get(75)
    return None if None in prices else prices


def _years_earlier(day: date, years: int) -> date:
    try:
        return day.replace(year=day.year - years)
    except ValueError:  # 29 February, and the earlier year has none
        return day.replace(year=day.year - years, day=28)


def _yearly_tax(car: Car, co2: float | None, tax: dict[str, Any]) -> float:
    if car.registered >= tax["flat_rate_from"]:
        return tax["flat_rate"]
    if car.registered < tax["co2_bands_from"]:
        small = round(car.engine_litres * 1000) <= tax["small_engine_cc"]
        return tax["small_engine_rate"] if small else tax["large_engine_rate"]
    if car.registered < tax["band_k_cap_before"]:
        co2 = min(co2, tax["band_k_cap_co2"])
    # The last band has no upper limit.
    return next(band["rate"] for band in tax["co2_bands"] if co2 <= band.get("up_to", co2))

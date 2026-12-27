"""Tests for Layer 5. All cars and prices here are SYNTHETIC, not real MarketCheck data.

The price source is a fake. No test makes a network call. Expected numbers are worked out by
hand in the comments.
"""

import tomllib
from datetime import date
from pathlib import Path

import pytest

from src.layers.layer2_fair_price import Car, similar_cars_query
from src.layers.layer5_cost_to_own import CostToOwn, cost_to_own

CONFIG = tomllib.loads(Path("config/layer5.toml").read_text())
LAYER2_CONFIG = tomllib.loads(Path("config/layer2.toml").read_text())
HYBRID = "Petrol Electric Hybrid"
FIESTA = Car("Ford", "Fiesta", "Petrol", 1.0, date(2019, 6, 15), 42000, 8995, None)
PERCENTILES = {"5": 1, "25": 5400, "50": 5800, "75": 6300, "95": 99999}
NAN = float("nan")


class FakeSearch:
    """Records the params of every call and answers with the same price statistics."""

    def __init__(self, count: int = 45, percentiles: dict | None = PERCENTILES):
        self.calls = []
        self.stats = {"count": count, "percentiles": percentiles}

    def __call__(self, params: dict) -> dict:
        self.calls.append(params)
        return {"stats": {"price": self.stats}}


def cost(co2=110, mpg=50, search=None, miles_per_year=7000, config=CONFIG, **changes) -> CostToOwn:
    car = FIESTA._replace(**changes)
    return cost_to_own(car, co2, mpg, search or FakeSearch(), miles_per_year, config, LAYER2_CONFIG)


def no_cost(reason: str, miles_per_year: int | None = 7000) -> CostToOwn:
    # All nine values are written out, so a wrong default in CostToOwn shows.
    return CostToOwn(None, None, None, None, None, None, miles_per_year, False, reason)


def older_car_query(registered: date, miles: int, **changes) -> dict:
    return similar_cars_query(FIESTA._replace(registered=registered, miles=miles, **changes), LAYER2_CONFIG)


def pounds(amount: float):
    """The amount to the penny."""
    return pytest.approx(amount, abs=0.005)


def test_worked_example():
    # Value lost: (8,995 - 5,800) / 3 = 1,065.00
    # Fuel: 7,000 x 4.54609 / 50 = 636.4526 litres, x 1.2 = 763.7431, x 1.483 = 1,132.63
    # Tax: 200. Fuel and tax together: 1,332.63
    # Low: (8,995 - 6,300) / 3 = 898.33. High: (8,995 - 5,400) / 3 = 1,198.33
    assert cost() == CostToOwn(
        per_year=pounds(2397.63),
        low=pounds(2230.96),
        high=pounds(2530.96),
        value_lost=pounds(1065.00),
        fuel=pounds(1132.63),
        tax=200,
        miles_per_year=7000,
        fuel_unreliable=False,
        no_cost_reason=None,
    )


@pytest.mark.parametrize(
    "fuel, expected, unreliable",
    [
        ("Diesel", 1387.72, False),  # 763.7431 litres x 1.817
        (HYBRID, 1132.63, True),  # petrol price
    ],
)
def test_fuel_price_by_fuel(fuel, expected, unreliable):
    result = cost(fuel=fuel)
    assert (result.fuel, result.fuel_unreliable) == (pounds(expected), unreliable)


@pytest.mark.parametrize(
    "fuel, given, used, fuel_cost, older_miles",
    [
        # The older car has 42,000 + 3 x the miles per year.
        ("Petrol", None, 4900, 792.84, 56700),  # 4,900 x 4.54609 / 50 x 1.2 x 1.483
        ("Diesel", None, 6900, 1367.90, 62700),  # 6,900 x 4.54609 / 50 x 1.2 x 1.817
        (HYBRID, None, 7000, 1132.63, 63000),
        ("Petrol", 10000, 10000, 1618.04, 72000),  # 10,000 x 4.54609 / 50 x 1.2 x 1.483
        ("Petrol", 0, 0, 0, 42000),  # 0 is a real answer, not a missing one
    ],
)
def test_fuel_and_older_car_use_the_same_miles_per_year(fuel, given, used, fuel_cost, older_miles):
    search = FakeSearch()
    result = cost(fuel=fuel, miles_per_year=given, search=search)
    assert (result.miles_per_year, result.fuel) == (used, pounds(fuel_cost))
    assert search.calls == [older_car_query(date(2016, 6, 15), older_miles, fuel=fuel)]


@pytest.mark.parametrize(
    "registered, co2, litres, expected",
    [
        (date(2017, 4, 1), 110, 1.0, 200),
        (date(2017, 4, 1), None, 1.0, 200),  # needs no CO2
        (date(2017, 3, 31), 110, 1.0, 20),
        (date(2017, 3, 31), 100, 1.0, 20),
        (date(2017, 3, 31), 101, 1.0, 20),
        (date(2017, 3, 31), 120, 1.0, 35),
        (date(2017, 3, 31), 121, 1.0, 170),
        (date(2017, 3, 31), 225, 1.0, 445),
        (date(2017, 3, 31), 226, 1.0, 760),
        (date(2017, 3, 31), 255, 1.0, 760),
        (date(2017, 3, 31), 256, 1.0, 790),
        (date(2006, 3, 22), 300, 1.0, 445),  # capped
        (date(2006, 3, 22), 120, 1.0, 35),  # below the cap
        (date(2006, 3, 23), 300, 1.0, 790),
        (date(2001, 3, 1), 120, 1.0, 35),
        (date(2001, 2, 28), 120, 1.5, 230),
        (date(2001, 2, 28), None, 1.6, 375),  # needs no CO2
        (date(2001, 2, 28), 120, 1.549, 230),
        (date(2001, 2, 28), 120, 1.55, 375),
    ],
)
def test_tax(registered, co2, litres, expected):
    result = cost(registered=registered, co2=co2, engine_litres=litres)
    assert result.tax == expected
    # Value lost 1,065.00 and fuel 1,132.63, as in the worked example.
    assert result.per_year == pounds(2197.63 + expected)


def test_decimal_mpg_and_co2():
    # Fuel: 7,000 x 4.54609 / 50.4 x 1.2 x 1.483. Tax: 120.5 is above 120, so the next band.
    result = cost(mpg=50.4, co2=120.5, registered=date(2010, 6, 15))
    assert (result.fuel, result.tax) == (pounds(1123.64), 170)


def test_tax_table_is_the_published_one():
    # gov.uk vehicle tax rate tables, docs/data-notes.md section 12.
    assert [(band.get("up_to"), band["rate"]) for band in CONFIG["tax"]["co2_bands"]] == [
        (100, 20), (110, 20), (120, 35), (130, 170), (140, 200), (150, 225), (165, 275),
        (175, 325), (185, 360), (200, 410), (225, 445), (255, 760), (None, 790),
    ]  # fmt: skip


@pytest.mark.parametrize(
    "changes, reason, miles_per_year",
    [
        ({"make": None}, "make, model or fuel missing", 7000),
        ({"model": None}, "make, model or fuel missing", 7000),
        ({"fuel": None}, "make, model or fuel missing", 7000),
        ({"price": None}, "no asking price", 7000),
        ({"price": 0}, "no asking price", 7000),
        ({"write_off": "Category N"}, "write-off", 7000),
        ({"registered": None}, "registration date missing", 7000),
        ({"miles": None}, "mileage missing", 7000),
        ({"fuel": "Electric", "miles_per_year": 9000}, "fuel not covered yet", 9000),  # the buyer's figure
        ({"fuel": "Electric", "miles_per_year": None}, "fuel not covered yet", None),  # no default
        ({"engine_litres": None}, "engine size missing", 7000),
        ({"engine_litres": 0}, "engine size missing", 7000),
        ({"mpg": None, "fuel": HYBRID}, "fuel consumption missing", 7000),  # not marked unreliable
        ({"mpg": None, "miles_per_year": None}, "fuel consumption missing", 4900),  # the default
        ({"co2": None, "registered": date(2017, 3, 31)}, "CO2 value missing", 7000),
        ({"co2": None, "registered": date(2001, 3, 1)}, "CO2 value missing", 7000),
        # Each reason together with the next one: the first in the order wins.
        ({"make": None, "price": None}, "make, model or fuel missing", 7000),
        ({"price": None, "write_off": "Category N"}, "no asking price", 7000),
        ({"write_off": "Category N", "registered": None}, "write-off", 7000),
        ({"registered": None, "miles": None}, "registration date missing", 7000),
        ({"miles": None, "fuel": "Electric"}, "mileage missing", 7000),
        ({"fuel": "Electric", "engine_litres": None}, "fuel not covered yet", 7000),
        ({"engine_litres": None, "mpg": None}, "engine size missing", 7000),
        ({"mpg": None, "co2": None, "registered": date(2010, 6, 15)}, "fuel consumption missing", 7000),
    ],
)
def test_no_cost_without_a_call(changes, reason, miles_per_year):
    search = FakeSearch()
    assert cost(search=search, **changes) == no_cost(reason, miles_per_year)
    assert search.calls == []


@pytest.mark.parametrize("value", ["50", "unknown", None, NAN, 0, -5])
@pytest.mark.parametrize("name, reason", [("mpg", "fuel consumption missing"), ("co2", "CO2 value missing")])
def test_unusable_mpg_or_co2_is_missing(name, reason, value):
    search = FakeSearch()
    result = cost(search=search, registered=date(2010, 6, 15), **{name: value})
    assert result == no_cost(reason)
    assert search.calls == []


@pytest.mark.parametrize(
    "count, percentiles",
    [
        (19, PERCENTILES),
        (20, None),
        (20, {"25": None, "50": None, "75": None}),
        (20, {}),
    ],
)
def test_no_price_for_the_older_car(count, percentiles):
    search = FakeSearch(count, percentiles)
    assert cost(search=search) == no_cost("no price for the older car")
    assert len(search.calls) == 1


def test_20_similar_older_cars_are_enough():
    assert cost(search=FakeSearch(20)).per_year == pounds(2397.63)


def test_percentile_keys_with_decimals_give_the_same_cost():
    search = FakeSearch(percentiles={"25.0": 5400, "50.0": 5800, "75.0": 6300})
    assert cost(search=search) == cost()


def test_future_value_above_the_asking_price():
    # (8,995 - 9,595) / 3 = -200.00, plus fuel and tax 1,332.63
    result = cost(search=FakeSearch(percentiles={"25": 9295, "50": 9595, "75": 9895}))
    assert result.value_lost == pounds(-200.00)
    assert result.per_year == pounds(1132.63)
    assert result.no_cost_reason is None


def test_asks_once_for_the_older_car():
    search = FakeSearch()
    cost(search=search)
    assert len(search.calls) == 1
    # 3 years older: 2016 plus or minus 1 year.
    # 42,000 + 3 x 7,000 = 63,000, plus or minus 10,000 miles.
    assert search.calls[0]["vehicle_registration_date_range"] == "20150101-20171231"
    assert search.calls[0]["miles_range"] == "53000-73000"


def test_car_registered_on_29_february():
    # 2017 has no 29 February. The query holds only the year, so the day itself does not show.
    search = FakeSearch()
    assert cost(search=search, registered=date(2020, 2, 29)).per_year == pounds(2397.63)
    assert search.calls == [older_car_query(date(2017, 2, 28), 63000)]


def test_holding_years_come_from_the_config():
    search = FakeSearch()
    result = cost(search=search, config={**CONFIG, "holding_years": 5})
    assert result.value_lost == pounds(639.00)  # 3,195 / 5
    # 5 years older, and 42,000 + 5 x 7,000 = 77,000 miles
    assert search.calls == [older_car_query(date(2014, 6, 15), 77000)]


def test_fuel_price_comes_from_the_config():
    config = {**CONFIG, "fuel_prices": {"petrol": 200, "diesel": 100}}
    assert cost(config=config).fuel == pounds(1527.49)  # 763.7431 litres x 2.00


def test_no_price_for_the_older_car_when_the_answer_has_no_percentiles():
    search = FakeSearch()
    del search.stats["percentiles"]
    assert cost(search=search).no_cost_reason == "no price for the older car"

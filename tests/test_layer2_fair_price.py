"""Tests for Layer 2. All ads and prices here are SYNTHETIC, not real MarketCheck data.

The price source is a fake. No test makes a network call. Expected numbers are worked out by
hand in the comments.
"""

import tomllib
from datetime import date
from pathlib import Path

import pytest

from src.layers.layer2_fair_price import (
    Car,
    PriceVerdict,
    TrialRow,
    car_from_listing,
    fair_price,
    print_summary,
    run_trial,
    similar_cars_query,
)

CONFIG = tomllib.loads(Path("config/layer2.toml").read_text())
TODAY = date(2026, 6, 30)  # not the real date, so a use of the machine clock would show
FIESTA = Car("Ford", "Fiesta", "Petrol", 1.0, date(2019, 6, 15), 42000, 8995, None)
FIESTA_QUERY = {
    "make": "Ford",
    "model": "Fiesta",
    "fuel_type": "Petrol",
    "engine_size_range": "0.95-1.049",
    "vehicle_registration_date_range": "20180101-20201231",
    "miles_range": "32000-52000",
    "rows": 0,
    "stats": "price",
    "dedup": "true",
}


def price_stats(count: int = 61, p25: float = 8200, p50: float = 8800, p75: float = 9400) -> dict:
    return {"count": count, "percentiles": {"5": 1, "25": p25, "50": p50, "75": p75, "95": 99999}}


class FakeSearch:
    """Records the params of every call. Answers with `stats`, or with the next list of ads."""

    def __init__(self, stats: dict | None = None, ads: list[list[dict]] | None = None):
        self.calls = []
        self.stats = stats or price_stats()
        self.ads = iter(ads or [])

    def __call__(self, params: dict) -> dict:
        self.calls.append(params)
        if "stats" in params:
            return {"stats": {"price": self.stats}}
        return {"listings": next(self.ads)}


def verdict_for(stats: dict | None = None, **changes) -> PriceVerdict:
    return fair_price(FIESTA._replace(**changes), FakeSearch(stats), TODAY, CONFIG)


def test_query_worked_example():
    assert similar_cars_query(FIESTA, CONFIG) == FIESTA_QUERY


def test_query_mileage_starts_at_zero():
    # 4,000 - 10,000 is below 0
    assert similar_cars_query(FIESTA._replace(miles=4000), CONFIG)["miles_range"] == "0-14000"


@pytest.mark.parametrize(
    "litres, expected",
    [
        (1.25, "1.25-1.349"),  # 1,250 cc is an exact half and goes up to bucket 1300
        (0.999, "0.95-1.049"),  # bucket 1000
        (1.6, "1.55-1.649"),  # bucket 1600
    ],
)
def test_query_engine_bucket(litres, expected):
    assert similar_cars_query(FIESTA._replace(engine_litres=litres), CONFIG)["engine_size_range"] == expected


def test_electric_car_is_searched_without_engine_size():
    search = FakeSearch()
    car = FIESTA._replace(fuel="Electric", engine_litres=None)
    assert fair_price(car, search, TODAY, CONFIG).position == "inside"
    expected = {**FIESTA_QUERY, "fuel_type": "Electric"}
    del expected["engine_size_range"]
    assert search.calls == [expected]


@pytest.mark.parametrize(
    "asking, position, gap, unusually_cheap",
    [
        (8995, "inside", 0.022159, False),  # 195 / 8,800
        (7400, "below", -0.159091, True),  # -1,400 / 8,800
        (8000, "below", -0.090909, False),  # -800 / 8,800
        (8200, "inside", -0.068182, False),  # equal to P25: -600 / 8,800
        (9400, "inside", 0.068182, False),  # equal to P75: 600 / 8,800
    ],
)
def test_verdict(asking, position, gap, unusually_cheap):
    assert verdict_for(price=asking) == PriceVerdict(
        position, None, asking, 8200, 8800, 9400, pytest.approx(gap, abs=1e-6), 61, unusually_cheap
    )


def test_verdict_example_from_the_brief():
    # 900 / 8,700 = 0.103448
    assert verdict_for(price_stats(34, 8250, 8700, 9200), price=9600) == PriceVerdict(
        "above", None, 9600, 8250, 8700, 9200, pytest.approx(0.103448, abs=1e-6), 34, False
    )


def test_gap_of_exactly_minus_15_percent_is_unusually_cheap():
    # -1,200 / 8,000 = -0.15
    verdict = verdict_for(price_stats(61, 7600, 8000, 8400), price=6800)
    assert (verdict.position, verdict.gap, verdict.unusually_cheap) == ("below", -0.15, True)


def test_percentile_keys_with_decimals_give_the_same_verdict():
    stats = {"count": 61, "percentiles": {"25.0": 8200, "50.0": 8800, "75.0": 9400}}
    assert verdict_for(stats) == verdict_for()


@pytest.mark.parametrize(
    "changes, reason",
    [
        ({"make": None}, "make, model or fuel missing"),
        ({"model": None}, "make, model or fuel missing"),
        ({"fuel": None}, "make, model or fuel missing"),
        ({"price": None}, "no asking price"),
        ({"price": 0}, "no asking price"),
        ({"write_off": "Category N"}, "write-off"),
        ({"price": 1499}, "price outside the covered range"),
        ({"price": 50001}, "price outside the covered range"),
        ({"registered": None}, "registration date missing"),
        ({"registered": date(2010, 6, 30)}, "older than 15 years"),  # 16 today
        ({"miles": None}, "mileage missing"),
        ({"engine_litres": None}, "engine size missing"),
        ({"write_off": "Category N", "price": 900}, "write-off"),  # the first reason counts
    ],
)
def test_no_verdict_without_a_call(changes, reason):
    search = FakeSearch()
    car = FIESTA._replace(**changes)
    # All nine values are written out here and below, so a wrong default in PriceVerdict shows.
    expected = PriceVerdict(None, reason, car.price, None, None, None, None, None, False)
    assert fair_price(car, search, TODAY, CONFIG) == expected
    assert search.calls == []


@pytest.mark.parametrize(
    "changes, position",
    [
        ({"price": 1500}, "below"),
        ({"price": 50000}, "above"),
        ({"registered": date(2010, 7, 1)}, "inside"),  # 16 tomorrow, so 15 today
    ],
)
def test_limits_still_get_a_verdict(changes, position):
    assert verdict_for(**changes).position == position


def test_mileage_zero_is_a_real_value():
    search = FakeSearch()
    assert fair_price(FIESTA._replace(miles=0), search, TODAY, CONFIG).position == "inside"
    assert search.calls == [{**FIESTA_QUERY, "miles_range": "0-10000"}]


def test_minimum_number_of_similar_cars():
    # 7,400 would be unusually cheap if there were enough similar cars
    assert verdict_for(price_stats(count=19), price=7400) == PriceVerdict(
        None, "fewer than 20 similar cars", 7400, None, None, None, None, 19, False
    )
    assert verdict_for(price_stats(count=20), price=7400).position == "below"


def test_spread_limit():
    # (10,200 - 8,000) / 8,800 = 0.25 exactly
    assert verdict_for(price_stats(61, 8000, 8800, 10200), price=7400).position == "below"
    assert verdict_for(price_stats(61, 8000, 8800, 10201), price=7400) == PriceVerdict(
        None, "prices of similar cars are too spread out", 7400, 8000, 8800, 10201, None, 61, False
    )


@pytest.mark.parametrize("stats", [{"count": 0}, {"count": 0, "percentiles": None}])
def test_no_similar_cars(stats):
    assert verdict_for(stats) == PriceVerdict(
        None, "fewer than 20 similar cars", 8995, None, None, None, None, 0, False
    )


@pytest.mark.parametrize(
    "percentiles",
    [
        {},  # no percentiles in the answer
        {"percentiles": None},
        {"percentiles": {}},
        {"percentiles": {"25": None, "50": 8800, "75": 9400}},
        {"percentiles": {"25": 8200, "50": None, "75": 9400}},
        {"percentiles": {"25": 8200, "50": 8800, "75": None}},
    ],
)
def test_enough_similar_cars_without_percentiles(percentiles):
    assert verdict_for({"count": 61, **percentiles}) == PriceVerdict(
        None, "price statistics not available", 8995, None, None, None, None, 61, False
    )


def test_answer_without_price_statistics_is_an_error():
    with pytest.raises(KeyError):
        fair_price(FIESTA, lambda params: {"stats": {}}, TODAY, CONFIG)


def listing(**changes) -> dict:
    """A synthetic ad for the car FIESTA."""
    return {
        "price": 8995,
        "miles": 42000,
        "vehicle_registration_date": "2019-06-15",
        "write_off_category": None,
        "build": {"make": "Ford", "model": "Fiesta", "fuel_type": "Petrol", "engine_size": 1.0},
        **changes,
    }


@pytest.mark.parametrize("registered", ["2019-06-15", "2019-06-15T00:00:00Z"])
def test_full_listing(registered):
    ad = listing(vehicle_registration_date=registered, write_off_category="Category S")
    assert car_from_listing(ad) == FIESTA._replace(write_off="Category S")


def test_listing_with_gaps():
    assert car_from_listing({"miles": None}) == Car(None, None, None, None, None, None, None, None)


@pytest.mark.parametrize(
    "changes, field, expected",
    [
        ({"price": "8995"}, "price", 8995),
        ({"price": ""}, "price", None),
        ({"price": "POA"}, "price", None),
        ({"price": "nan"}, "price", None),
        ({"miles": "42000"}, "miles", 42000),
        ({"miles": "unknown"}, "miles", None),
        ({"miles": "inf"}, "miles", None),
        ({"build": {"engine_size": "1.0"}}, "engine_litres", 1.0),
        ({"build": {"engine_size": "1.0L"}}, "engine_litres", None),
        ({"vehicle_registration_date": "15/06/2019"}, "registered", None),
        ({"vehicle_registration_date": "2019"}, "registered", None),
        ({"vehicle_registration_date": 20190615}, "registered", None),
    ],
)
def test_listing_with_malformed_values(changes, field, expected):
    assert getattr(car_from_listing(listing(**changes)), field) == expected


def test_listing_mileage_with_decimals_becomes_a_whole_number():
    car = car_from_listing(listing(miles=42000.0))
    assert similar_cars_query(car, CONFIG)["miles_range"] == "32000-52000"


def test_trial_calls_and_rows():
    config = {**CONFIG, "trial": {"rows_per_call": 3, "mileage_bands": [[0, 49999], [50000, 90000]]}}
    families = [
        {"family": "FIESTA", "make": "Ford", "models": ["Fiesta", "Fiesta Active"]},
        {"family": "GOLF", "make": "Volkswagen", "models": ["Golf"]},
    ]
    golf_build = {"make": "Volkswagen", "model": "Golf", "fuel_type": "Petrol", "engine_size": 1.5}
    search = FakeSearch(ads=[
        [listing(), listing(price=None)],
        [],
        [listing(build=golf_build, price=9600)],
        [listing(build=golf_build, miles=60000, price=8000)],
    ])
    rows = list(run_trial(families, search, TODAY, config))

    fiesta = {"make": "Ford", "model": "Fiesta,Fiesta Active", "rows": 3, "dedup": "true"}
    golf = {"make": "Volkswagen", "model": "Golf", "rows": 3, "dedup": "true"}
    golf_query = {
        **FIESTA_QUERY, "make": "Volkswagen", "model": "Golf", "engine_size_range": "1.45-1.549"
    }
    assert search.calls == [
        {**fiesta, "miles_range": "0-49999"},
        FIESTA_QUERY,  # one statistics call: the ad without a price needs none
        {**fiesta, "miles_range": "50000-90000"},
        {**golf, "miles_range": "0-49999"},
        golf_query,
        {**golf, "miles_range": "50000-90000"},
        {**golf_query, "miles_range": "50000-70000"},
    ]
    golf_car = FIESTA._replace(make="Volkswagen", model="Golf", engine_litres=1.5)
    assert [(row.family, row.car) for row in rows] == [
        ("FIESTA", FIESTA),
        ("FIESTA", FIESTA._replace(price=None)),
        ("GOLF", golf_car._replace(price=9600)),
        ("GOLF", golf_car._replace(miles=60000, price=8000)),
    ]
    assert [(row.verdict.position, row.verdict.no_verdict_reason) for row in rows] == [
        ("inside", None), (None, "no asking price"), ("above", None), ("below", None)
    ]


def test_trial_continues_after_an_answer_without_ads():
    config = {**CONFIG, "trial": {"rows_per_call": 3, "mileage_bands": [[0, 1], [2, 3], [4, 99999]]}}
    answers = {"0-1": {"listings": None}, "2-3": {}, "4-99999": {"listings": [listing()]}}

    def search(params: dict) -> dict:
        return {"stats": {"price": price_stats()}} if "stats" in params else answers[params["miles_range"]]

    families = [{"family": "FIESTA", "make": "Ford", "models": ["Fiesta"]}]
    rows = list(run_trial(families, search, TODAY, config))
    assert rows == [TrialRow("FIESTA", FIESTA, verdict_for())]


def test_trial_keeps_the_cars_judged_before_a_failed_call():
    fake = FakeSearch(ads=[[listing(), listing(price=7400), listing(price=8000)]])

    def search(params: dict) -> dict:
        if len(fake.calls) == 3:  # sample ads, first car, second car. The third car's call fails
            raise RuntimeError("no answer")
        return fake(params)

    families = [{"family": "FIESTA", "make": "Ford", "models": ["Fiesta"]}]
    rows = []
    with pytest.raises(RuntimeError, match="no answer"):
        for row in run_trial(families, search, TODAY, CONFIG):
            rows.append(row)
    assert rows == [
        TrialRow("FIESTA", FIESTA, verdict_for()),
        TrialRow("FIESTA", FIESTA._replace(price=7400), verdict_for(price=7400)),
    ]


def test_client_keeps_every_listing_field_that_is_read():
    # Without write_off_category in the list, written-off cars would silently get a normal verdict.
    kept = tomllib.loads(Path("config/marketcheck.toml").read_text())["keep_listing_fields"]
    assert {"price", "miles", "vehicle_registration_date", "write_off_category", "build"} <= set(kept)


def summary_lines(capsys, rows: list[TrialRow]) -> list[str]:
    """The printed lines, with runs of spaces made single."""
    families = [
        {"family": "FIESTA", "make": "Ford", "models": ["Fiesta"]},
        {"family": "GOLF", "make": "Volkswagen", "models": ["Golf"]},
    ]
    print_summary(rows, families, calls=7, max_calls=250)
    return [" ".join(line.split()) for line in capsys.readouterr().out.splitlines()]


def test_summary_counts_and_shares(capsys):
    # 4 cars, 3 verdicts: 2 below (1 of them unusually cheap), 1 inside, 0 above
    rows = [
        TrialRow("FIESTA", FIESTA, verdict_for(price=7400)),
        TrialRow("FIESTA", FIESTA, verdict_for(price=8000)),
        TrialRow("GOLF", FIESTA, verdict_for()),
        TrialRow("GOLF", FIESTA, verdict_for(price=None)),
    ]
    lines = summary_lines(capsys, rows)
    for expected in (
        "Sample cars 4", "With a verdict 3 75.0%", "below 2 66.7%", "inside 1 33.3%", "above 0 0.0%",
        "unusually cheap 1 33.3%", "no asking price 1 25.0%", "FIESTA 2 cars 2 verdicts",
        "GOLF 2 cars 1 verdicts", "Calls used: 7 of 250",
    ):
        assert expected in lines


def test_summary_without_cars_or_verdicts(capsys):
    assert "With a verdict 0 -" in summary_lines(capsys, [])
    lines = summary_lines(capsys, [TrialRow("FIESTA", FIESTA, verdict_for(miles=None))])
    assert "With a verdict 0 0.0%" in lines
    assert "inside 0 -" in lines
    assert "mileage missing 1 100.0%" in lines


def test_summary_lists_a_family_without_ads(capsys):
    lines = summary_lines(capsys, [TrialRow("FIESTA", FIESTA, verdict_for())])
    start = lines.index("Per family")
    assert lines[start + 1 : start + 3] == ["FIESTA 1 cars 1 verdicts", "GOLF 0 cars 0 verdicts"]

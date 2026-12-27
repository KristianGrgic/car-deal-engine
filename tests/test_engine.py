"""Tests for one search through all parts of the engine.

All ads, prices, units and histories here are SYNTHETIC. The price source is a fake, so no test
makes a network call. The config files and name tables are the real ones.
"""

import json
from datetime import date
from pathlib import Path

import pytest
from conftest import FEWER, LISTING, FakeSearch

from src.api.engine import search_cars

TODAY = date(2026, 12, 27)
DEARER = {**LISTING, "price": 9400}


def run(engine, search, family="FIESTA", miles_per_year=None) -> dict:
    """The answer as a client reads it, after JSON."""
    answer = search_cars(
        engine, search, TODAY, family, budget=9000, max_miles=60000, miles_per_year=miles_per_year
    )
    return json.loads(json.dumps(answer))


def pounds(amount: float):
    """The amount to the penny."""
    return pytest.approx(amount, abs=0.005)


def test_first_call_asks_for_the_ads(engine):
    search = FakeSearch([])
    assert run(engine, search)["cars"] == []
    assert search.calls == [{
        "make": "Ford", "model": "Fiesta", "price_range": "0-9450", "miles_range": "0-60000",
        "rows": 10, "dedup": "true",
    }]


def test_all_models_of_a_family_are_asked_for(engine):
    search = FakeSearch([])
    run(engine, search, family="GOLF")
    assert (search.calls[0]["make"], search.calls[0]["model"]) == (
        "Volkswagen", "Golf,Golf GTI,Golf R,Golf R32"
    )


def test_one_complete_car(engine):
    # Value lost: (8,995 - 5,800) / 3 = 1,065.00. Tax: 200.
    # Fuel: 4,900 x 4.54609 / 50 x 1.2 x 1.483 = 792.8417. Fuel and tax together: 992.8417
    # Low: (8,995 - 6,300) / 3 = 898.3333, in total 1,891.175. High: (8,995 - 5,400) / 3 = 1,198.3333,
    # in total 2,191.175
    price_sentence = (
        "Compared with 34 similar cars, the asking price of £8,995 is below the range of £9,200 to £10,100."
    )
    model_sentences = [
        f"This model's MOT defect record: {FEWER} (ratio 0.70, from 51,000 MOT tests). "
        "A ratio of 1.00 means the same as similar cars, and lower is better.",
        "Cars of this age, mileage and fuel record a serious defect at 7 of 100 MOT tests.",
    ]
    record_sentence = "This car's record shows no warning signs."
    cost_sentences = [
        "It costs about £2,058 a year to own, between £1,891 and £2,191, without repairs and insurance.",
        "Based on 4,900 miles a year, over 3 years.",
    ]
    answer = run(engine, FakeSearch([LISTING]))
    assert answer["family"] == "FIESTA" and answer["stopped_early"] is None
    assert answer["cars"] == [{
        "car": {
            "make": "Ford", "model": "Fiesta", "fuel": "Petrol", "engine_litres": 1.0,
            "registered": "2019-06-15", "miles": 42000,
        },
        "verdict": "Strong candidate",
        "price": {
            "asking": 8995, "p25": 9200, "p50": 9600, "p75": 10100, "position": "below",
            "n_similar": 34, "unusually_cheap": False, "no_verdict_reason": None,
            "sentences": [price_sentence],
        },
        "model_risk": {
            "ratio": 0.7, "label": FEWER, "tests": 51000, "defect_rate": 0.07, "no_record_reason": None,
            "sentences": model_sentences,
        },
        "record": {"status": "clean", "points": 0, "flags": [], "sentences": [record_sentence]},
        "cost_per_year": {
            "mid": pounds(2057.84), "low": pounds(1891.175), "high": pounds(2191.175), "years": 3,
            "value_lost": pounds(1065.00), "fuel": pounds(792.84), "tax": 200,
            "miles_per_year": 4900, "fuel_unreliable": False, "no_cost_reason": None,
            "sentences": cost_sentences,
        },
        "reasons": [price_sentence, *model_sentences, record_sentence, *cost_sentences],
        "limits": engine.layer6["limits"]["texts"],
        "top_picks": ["best overall"],
    }]


def test_stand_in_history_decides_the_verdict(engine):
    # Same price position as the complete car, but the similar car of 2018 has rust.
    [car] = run(engine, FakeSearch([{**LISTING, "vehicle_registration_date": "2018-06-15"}]))["cars"]
    assert [flag["name"] for flag in car["record"]["flags"]] == ["structural_corrosion"]
    assert (car["price"]["position"], car["verdict"]) == ("below", "Check carefully")


def test_no_seller_data_goes_out(engine):
    personal = {
        "dealer": {"name": "Synthetic Motors", "phone": "01632 960000"},
        "vehicle_registration_mark": "ZZ19ZZZ",
        "vdp_url": "https://ads.example.com/1",
    }
    answer = run(engine, FakeSearch([{**LISTING, **personal}]))
    assert len(answer["cars"]) == 1
    for text in ("Synthetic Motors", "01632 960000", "ZZ19ZZZ", "ads.example.com"):
        assert text not in json.dumps(answer)


@pytest.mark.parametrize(
    "seller_type, flags", [("fsbo", ["private_seller"]), ("dealer", []), (None, [])]
)
def test_private_seller(engine, seller_type, flags):
    listing = {**LISTING, "seller_type": seller_type}
    if seller_type is None:
        del listing["seller_type"]
    [car] = run(engine, FakeSearch([listing]))["cars"]
    assert [flag["name"] for flag in car["record"]["flags"]] == flags


def test_car_without_a_stand_in_history(engine):
    # The histories hold no car of 2020.
    [car] = run(engine, FakeSearch([{**LISTING, "vehicle_registration_date": "2020-06-15"}]))["cars"]
    assert (car["record"]["status"], car["verdict"]) == ("unknown", "Not enough data")
    assert car["price"]["position"] == "below"


def test_listing_without_a_registration_date(engine):
    listing = {name: value for name, value in LISTING.items() if name != "vehicle_registration_date"}
    [car] = run(engine, FakeSearch([listing]))["cars"]
    assert car["car"]["registered"] is None
    assert car["record"]["status"] == "unknown"


def test_listing_without_build(engine):
    listing = {name: value for name, value in LISTING.items() if name != "build"}
    [car] = run(engine, FakeSearch([listing]))["cars"]
    assert car["reasons"] == [
        "No price verdict: make, model or fuel missing.",
        "No MOT record for this model: model is not one of the covered families.",
        "This car's record shows no warning signs.",
        "No yearly cost: make, model or fuel missing.",
    ]


@pytest.mark.parametrize("empty", [{}, {"listings": None}])
def test_answer_without_listings(engine, empty):
    answer = run(engine, lambda params: {"num_found": 0, **empty})
    assert (answer["cars"], answer["stopped_early"]) == ([], None)


def test_tax_uses_the_co2_value_of_the_ad(engine):
    listing = {
        **LISTING, "vehicle_registration_date": "2010-06-15",
        "build": {**LISTING["build"], "performance_co2": 150},
    }
    [car] = run(engine, FakeSearch([listing]))["cars"]
    assert car["cost_per_year"]["tax"] == 225  # the band from 141 to 150 g/km


@pytest.mark.parametrize(
    "missing, registered, reason",
    [
        ("combined_mpg", "2019-06-15", "fuel consumption missing"),
        ("performance_co2", "2010-06-15", "CO2 value missing"),
    ],
)
def test_missing_fuel_and_tax_values_are_not_invented(engine, missing, registered, reason):
    build = {name: value for name, value in LISTING["build"].items() if name != missing}
    listing = {**LISTING, "vehicle_registration_date": registered, "build": build}
    [car] = run(engine, FakeSearch([listing]))["cars"]
    assert (car["cost_per_year"]["mid"], car["cost_per_year"]["no_cost_reason"]) == (None, reason)


def test_better_verdict_comes_first(engine):
    # Different mileages, so a car block on the wrong result would show.
    cars = run(engine, FakeSearch([{**DEARER, "miles": 43000}, LISTING]))["cars"]
    assert [(car["car"]["miles"], car["price"]["asking"], car["verdict"], car["top_picks"]) for car in cars] == [
        (42000, 8995, "Strong candidate", ["best overall", "cheapest to own", "lowest risk"]),
        (43000, 9400, "Fair deal", []),
    ]


@pytest.mark.parametrize(
    "given, used, fuel",
    [
        (7000, 7000, 1132.63),  # 7,000 x 4.54609 / 50 x 1.2 x 1.483
        (None, 4900, 792.84),
    ],
)
def test_miles_per_year(engine, given, used, fuel):
    [car] = run(engine, FakeSearch([LISTING]), miles_per_year=given)["cars"]
    assert (car["cost_per_year"]["miles_per_year"], car["cost_per_year"]["fuel"]) == (used, pounds(fuel))


def test_calls_per_car(engine):
    complete, without_price = FakeSearch([LISTING]), FakeSearch([{**LISTING, "price": None}])
    run(engine, complete)
    [car] = run(engine, without_price)["cars"]

    # The listing call, then the similar cars, then the cars three years older.
    ranges = [call.get("vehicle_registration_date_range") for call in complete.calls]
    assert ranges == [None, "20180101-20201231", "20150101-20171231"]
    assert len(without_price.calls) == 1
    assert car["price"]["no_verdict_reason"] == "no asking price"


@pytest.mark.parametrize("fail_at", [6, 7])  # the first and the second call for the third car
def test_failed_call_keeps_the_finished_cars(engine, fail_at):
    search = FakeSearch([DEARER, LISTING, LISTING, LISTING], fail_at)
    answer = run(engine, search)
    assert [(car["price"]["asking"], car["top_picks"]) for car in answer["cars"]] == [
        (8995, ["best overall", "cheapest to own", "lowest risk"]), (9400, [])
    ]
    assert answer["stopped_early"] == "HTTP 429: Quota exhausted"
    assert len(search.calls) == fail_at


def test_failed_listing_call_gives_no_cars(engine):
    answer = run(engine, FakeSearch([LISTING], fail_at=1))
    assert (answer["cars"], answer["stopped_early"]) == ([], "HTTP 429: Quota exhausted")


def test_answer_shows_the_calls_of_today_and_the_limit(engine):
    counter = Path(engine.marketcheck["calls_file"])
    counter.parent.mkdir(parents=True)
    counter.write_text(f"{date.today()} 21")
    answer = run(engine, FakeSearch([]))
    assert (answer["calls_today"], answer["max_calls_per_day"]) == (21, 100)

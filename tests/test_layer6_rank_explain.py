"""Tests for Layer 6. All cars, prices and records here are SYNTHETIC.

Expected texts are written out in full, so a change of a template in config/layer6.toml shows.
"""

import json
import tomllib
from pathlib import Path

import pytest

from src.joins.model_record import ModelRecord
from src.layers.layer2_fair_price import PriceVerdict
from src.layers.layer4_car_record import CarRecord, Flag
from src.layers.layer5_cost_to_own import CostToOwn
from src.layers.layer6_rank_explain import Result, build_result, rank

CONFIG = tomllib.loads(Path("config/layer6.toml").read_text())
SAME, MORE = "about the same", "more defects than similar cars"
# gap: (9,600 - 8,700) / 8,700 = 0.103
PRICE = PriceVerdict("above", None, 9600, 8250, 8700, 9200, 0.103, 34)
NO_PRICE = PriceVerdict(None, "write-off", 9600)
CLEAN = CarRecord("clean", 0, ())
UNKNOWN = CarRecord("unknown", 0, ())
GAP = Flag("test_gap", 1, "There was a gap.", "Was the car off the road?")
RUST = Flag("corrosion_advisory", 2, "A test noted rust.", "Was it treated?")
DROP = Flag("mileage_drop", 3, "The mileage was lower.", "Why is it lower?")
CLEAN_WITH_FLAG = CarRecord("clean", 1, (GAP,))
CONCERNS = CarRecord("minor concerns", 2, (RUST,))
FLAGS = CarRecord("flags", 6, (DROP, RUST, GAP))
MODEL = ModelRecord(0.92, 0.88, 0.96, SAME, 41200, 2024)
COST = CostToOwn(2450, 2200, 2750, 1100, 1150, 200, 7000)
AD = {"heading": "Ford Fiesta", "miles": 42000}
NO_COST = CostToOwn(None, None, None, None, None, None, 7000, no_cost_reason="mileage missing")


def build(price=PRICE, record=CLEAN, model=MODEL, defect_rate=None, cost=COST, config=CONFIG) -> Result:
    return build_result(AD, price, record, model, defect_rate, cost, 3, config)


def car(asking, position="below", record=CLEAN, ratio=1.0, label=SAME, cost=2000) -> Result:
    """A result to rank. The asking price only tells the cars apart."""
    model = MODEL._replace(ratio=ratio, label=label)
    if ratio is None:
        model = ModelRecord(no_record_reason="engine size missing")
    return build(
        PRICE._replace(position=position, asking=asking),
        record,
        model,
        cost=NO_COST if cost is None else COST._replace(per_year=cost),
    )


def ranked(*cars: Result) -> list[tuple[int, tuple[str, ...]]]:
    return [(result.price["asking"], result.top_picks) for result in rank(cars, CONFIG)]


def test_example_of_the_brief():
    price = "Compared with 34 similar cars, the asking price of £9,600 is above the range of £8,250 to £9,200."
    model = (
        "This model's MOT defect record: about the same (ratio 0.92, from 41,200 MOT tests)."
        " A ratio of 1.00 means the same as similar cars, and lower is better."
    )
    record = "This car's record shows no warning signs."
    cost = "It costs about £2,450 a year to own, between £2,200 and £2,750, without repairs and insurance."
    basis = "Based on 7,000 miles a year, over 3 years."
    assert build() == Result(
        car={"heading": "Ford Fiesta", "miles": 42000},
        verdict="Good car, pricey",
        price={
            "asking": 9600, "p25": 8250, "p50": 8700, "p75": 9200, "position": "above",
            "n_similar": 34, "unusually_cheap": False, "no_verdict_reason": None, "sentences": [price],
        },
        model_risk={
            "ratio": 0.92, "label": SAME, "tests": 41200, "defect_rate": None, "no_record_reason": None,
            "sentences": [model],
        },
        record={"status": "clean", "points": 0, "flags": [], "sentences": [record]},
        cost_per_year={
            "mid": 2450, "low": 2200, "high": 2750, "years": 3, "value_lost": 1100, "fuel": 1150,
            "tax": 200, "miles_per_year": 7000, "fuel_unreliable": False, "no_cost_reason": None,
            "sentences": [cost, basis],
        },
        reasons=(price, model, record, cost, basis),
        limits=tuple(CONFIG["limits"]["texts"]),
        top_picks=(),
    )


@pytest.mark.parametrize(
    "record, position, verdict",
    [
        (CLEAN, "below", "Strong candidate"),
        (CLEAN, "inside", "Fair deal"),
        (CLEAN, "above", "Good car, pricey"),
        (CONCERNS, "below", "Strong candidate"),
        (CONCERNS, "inside", "Fair deal"),
        (CONCERNS, "above", "Good car, pricey"),
        (FLAGS, "below", "Check carefully"),
        (FLAGS, "inside", "Risky at this price"),
        (FLAGS, "above", "Skip"),
    ],
)
def test_verdict_table(record, position, verdict):
    assert build(PRICE._replace(position=position), record).verdict == verdict


@pytest.mark.parametrize("price, record", [(PRICE, UNKNOWN), (NO_PRICE, CLEAN), (NO_PRICE, UNKNOWN)])
def test_not_enough_data(price, record):
    assert build(price, record).verdict == "Not enough data"


def test_more_defects_does_not_change_the_verdict():
    model = MODEL._replace(ratio=1.4, label=MORE)
    assert build(PRICE._replace(position="below"), model=model).verdict == "Strong candidate"


@pytest.mark.parametrize(
    "changes, part, sentences",
    [
        (
            {"price": PRICE._replace(position="below", asking=8000)}, "price",
            ["Compared with 34 similar cars, the asking price of £8,000 is below the range of £8,250 to £9,200."],
        ),
        (
            {"price": PRICE._replace(position="inside", asking=12345, p25=11999.6, p75=13000.4)}, "price",
            ["Compared with 34 similar cars, the asking price of £12,345 is inside the range of £12,000 to £13,000."],
        ),
        ({"price": NO_PRICE}, "price", ["No price verdict: write-off."]),
        (
            {"price": PRICE._replace(position="below", asking=7308, gap=-0.16, unusually_cheap=True)}, "price",
            [
                "Compared with 34 similar cars, the asking price of £7,308 is below the range of £8,250 to £9,200.",
                "It is priced 16% below the middle of similar cars. Ask why it is this cheap.",
            ],
        ),
        (
            {"model": MODEL._replace(ratio=1.4, label=MORE), "defect_rate": 0.193}, "model_risk",
            [
                "This model's MOT defect record: more defects than similar cars (ratio 1.40, from 41,200 MOT tests)."
                " A ratio of 1.00 means the same as similar cars, and lower is better.",
                "Cars of this age, mileage and fuel record a serious defect at 19 of 100 MOT tests.",
            ],
        ),
        (
            {"model": ModelRecord(no_record_reason="engine size missing")}, "model_risk",
            ["No MOT record for this model: engine size missing."],
        ),
        (
            {"model": ModelRecord(no_record_reason="engine size missing"), "defect_rate": 0.0}, "model_risk",
            [
                "No MOT record for this model: engine size missing.",
                "Cars of this age, mileage and fuel record a serious defect at 0 of 100 MOT tests.",
            ],
        ),
        ({"record": CONCERNS}, "record", ["This car's record shows 1 warning sign."]),
        ({"record": FLAGS}, "record", ["This car's record shows 3 warning signs."]),
        ({"record": UNKNOWN}, "record", ["This car's MOT history is not available."]),
        (
            {"cost": COST._replace(per_year=2397.63, low=2230.96, high=2530.96, fuel_unreliable=True)},
            "cost_per_year",
            [
                "It costs about £2,398 a year to own, between £2,231 and £2,531, without repairs and insurance."
                " The fuel part is unreliable for hybrids.",
                "Based on 7,000 miles a year, over 3 years.",
            ],
        ),
        ({"cost": NO_COST}, "cost_per_year", ["No yearly cost: mileage missing."]),
    ],
)
def test_sentences(changes, part, sentences):
    assert getattr(build(**changes), part)["sentences"] == sentences


def test_reasons_are_the_sentences_of_all_parts_in_order():
    price = PRICE._replace(position="below", gap=-0.16, unusually_cheap=True)
    result = build(price, defect_rate=0.193)
    # Price 2, model 2, record 1, cost 2.
    assert [reason.split()[0] for reason in result.reasons] == [
        "Compared", "It", "This", "Cars", "This", "It", "Based",
    ]
    assert result.reasons == (
        *result.price["sentences"], *result.model_risk["sentences"],
        *result.record["sentences"], *result.cost_per_year["sentences"],
    )


def test_clean_record_with_one_flag():
    result = build(record=CLEAN_WITH_FLAG)
    assert result.reasons[2] == "This car's record shows 1 warning sign."
    assert result.verdict == "Good car, pricey"


def test_flags_travel_in_the_record_only():
    result = build(record=FLAGS)
    assert result.record == {
        "status": "flags",
        "points": 6,
        "flags": [
            {"name": "mileage_drop", "sentence": "The mileage was lower.", "question": "Why is it lower?"},
            {"name": "corrosion_advisory", "sentence": "A test noted rust.", "question": "Was it treated?"},
            {"name": "test_gap", "sentence": "There was a gap.", "question": "Was the car off the road?"},
        ],
        "sentences": ["This car's record shows 3 warning signs."],
    }
    reasons = " ".join(result.reasons)
    assert not any(flag.sentence in reasons or flag.question in reasons for flag in FLAGS.flags)
    # Lists stay lists in JSON; a NamedTuple would come back as a list and differ from a dict.
    assert json.loads(json.dumps(result.record)) == result.record


def test_limits_are_always_all_there():
    assert build().limits == (
        "Condition, service history and extras are not visible to us.",
        "Prices are asking prices in ads, not sale prices.",
        "The MOT does not test the engine, clutch or gearbox.",
    )


def test_order_by_verdict():
    cars = [
        car(1, record=UNKNOWN),
        car(2, "above", FLAGS),
        car(3, "inside", FLAGS),
        car(4, "below", FLAGS),
        car(5, "above"),
        car(6, "inside"),
        car(7, "below"),
    ]
    results = rank(cars, CONFIG)
    assert [result.verdict for result in results] == CONFIG["verdict_order"]
    assert [result.price["asking"] for result in results] == [7, 6, 5, 4, 3, 2, 1]


def test_order_by_cost_within_a_verdict():
    # Cars 3 and 4 are equal and keep their order. The dearer Strong candidate stays before Fair deal.
    # A cost of 0 or below is a cost, not a missing one.
    cars = [
        car(1, "inside", cost=100), car(2, cost=None), car(3, cost=2500), car(4, cost=2500),
        car(5, cost=2100), car(6, cost=0), car(7, cost=-50),
    ]
    assert [asking for asking, _ in ranked(*cars)] == [7, 6, 5, 3, 4, 2, 1]


def test_one_car_can_carry_two_labels():
    # Car 1 is first and the cheapest. Car 2 is only the second cheapest, so it gets no label for that.
    cars = [car(1, cost=1800, ratio=0.9), car(2, cost=1900, ratio=0.8), car(3, "inside", cost=2000)]
    assert ranked(*cars) == [(1, ("best overall", "cheapest to own")), (2, ("lowest risk",)), (3, ())]


def test_one_car_can_carry_all_labels():
    cars = [car(1, cost=1800, ratio=0.7), car(2, cost=1900, ratio=0.8)]
    assert ranked(*cars) == [(1, ("best overall", "cheapest to own", "lowest risk")), (2, ())]


def test_three_labels_on_three_cars():
    cars = [car(1, cost=2500, ratio=1.1), car(2, "inside", cost=1500), car(3, "inside", cost=1600, ratio=0.8)]
    assert ranked(*cars) == [(1, ("best overall",)), (2, ("cheapest to own",)), (3, ("lowest risk",))]


def test_ties_go_to_the_first_in_display_order():
    # Cars 2 and 3 tie on cost and on ratio.
    cars = [car(1, cost=2500, ratio=1.1), car(2, "inside", ratio=0.8), car(3, "inside", ratio=0.8)]
    assert ranked(*cars) == [(1, ("best overall",)), (2, ("cheapest to own", "lowest risk")), (3, ())]


def test_more_defects_gets_no_label():
    # Car 1 is the cheapest with the lowest ratio, and does not count as a car to compare with either.
    cars = [car(1, cost=1000, ratio=0.5, label=MORE), car(2)]
    assert ranked(*cars) == [(1, ()), (2, ("best overall",))]


@pytest.mark.parametrize("record", [CONCERNS, CLEAN_WITH_FLAG])
def test_a_car_with_a_flag_is_not_lowest_risk(record):
    cars = [car(1, cost=1000, ratio=0.9), car(2, cost=1100, ratio=0.8), car(3, cost=1200, record=record, ratio=0.5)]
    assert ranked(*cars) == [(1, ("best overall", "cheapest to own")), (2, ("lowest risk",)), (3, ())]


def test_one_car_with_a_cost_is_not_cheapest_to_own():
    cars = [car(1), car(2, cost=None, ratio=0.9), car(3, cost=None)]
    assert ranked(*cars) == [(1, ("best overall",)), (2, ("lowest risk",)), (3, ())]


def test_one_car_with_a_ratio_is_not_lowest_risk():
    cars = [car(1), car(2, cost=2100, ratio=None), car(3, cost=2200, ratio=None)]
    assert ranked(*cars) == [(1, ("best overall", "cheapest to own")), (2, ()), (3, ())]


def test_one_eligible_car_gets_only_best_overall():
    assert ranked(car(1), car(2, "above", cost=100, ratio=0.5)) == [(1, ("best overall",)), (2, ())]


def test_other_verdicts_get_no_label():
    cars = [
        car(1, "above"), car(2, "below", FLAGS), car(3, "inside", FLAGS), car(4, "above", FLAGS),
        car(5, record=UNKNOWN),
    ]
    assert ranked(*cars) == [(1, ()), (2, ()), (3, ()), (4, ()), (5, ())]


def test_texts_come_from_the_config():
    config = {
        **CONFIG,
        "verdicts": {**CONFIG["verdicts"], "clean": {"above": "Nice but dear"}},
        "reasons": {**CONFIG["reasons"], "record_clean": "All good."},
        "verdict_order": ["Nice but dear"],
        "top_pick_verdicts": ["Nice but dear"],
        "top_picks": {**CONFIG["top_picks"], "best_overall": "our favourite"},
    }
    result = build(config=config)
    assert result.verdict == "Nice but dear"
    assert result.reasons[2] == "All good."
    assert rank([result], config)[0].top_picks == ("our favourite",)


def test_config_has_no_forbidden_words():
    texts = Path("config/layer6.toml").read_text().lower()  # comments included
    assert [word for word in ("overpriced", "fraud", "clocked", "scam") if word in texts] == []

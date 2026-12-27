"""Layer 6: rank and explain.

Puts the results of the other layers for one ad together: a verdict, one plain sentence per part
with its number and sample size, and the limits. Also orders a list of results and marks up to
three top picks.
Definitions: docs/PROJECT_BRIEF.md section 4. Texts and order: config/layer6.toml.
"""

from collections.abc import Sequence
from typing import Any, NamedTuple

from src.joins.model_record import ModelRecord
from src.layers.layer2_fair_price import PriceVerdict
from src.layers.layer4_car_record import CarRecord
from src.layers.layer5_cost_to_own import CostToOwn


class Result(NamedTuple):
    """One ad. The dicts hold only plain values, ready for JSON. Only the sentences round numbers."""

    car: dict[str, Any]  # as the caller gives it
    verdict: str
    price: dict[str, Any]
    model_risk: dict[str, Any]
    record: dict[str, Any]
    cost_per_year: dict[str, Any]
    reasons: tuple[str, ...]  # the sentences of all parts
    limits: tuple[str, ...]
    top_picks: tuple[str, ...] = ()


def build_result(
    car: dict[str, Any],
    price: PriceVerdict,
    record: CarRecord,
    model: ModelRecord,
    defect_rate: float | None,
    cost: CostToOwn,
    years: int,
    config: dict[str, Any],
) -> Result:
    """The result for one ad. `years` is the holding period behind the cost."""
    texts = config["reasons"]
    price_part = {
        "asking": price.asking,
        "p25": price.p25,
        "p50": price.p50,
        "p75": price.p75,
        "position": price.position,
        "n_similar": price.n_similar,
        "unusually_cheap": price.unusually_cheap,
        "no_verdict_reason": price.no_verdict_reason,
        "sentences": _price_sentences(price, texts),
    }
    model_part = {
        "ratio": model.ratio,
        "label": model.label,
        "tests": model.tests,
        "defect_rate": defect_rate,
        "no_record_reason": model.no_record_reason,
        "sentences": _model_sentences(model, defect_rate, texts),
    }
    record_part = {
        "status": record.status,
        "points": record.points,
        "flags": [
            {"name": flag.name, "sentence": flag.sentence, "question": flag.question}
            for flag in record.flags
        ],
        "sentences": [_record_sentence(record, texts)],
    }
    cost_part = {
        "mid": cost.per_year,
        "low": cost.low,
        "high": cost.high,
        "years": years,
        "value_lost": cost.value_lost,
        "fuel": cost.fuel,
        "tax": cost.tax,
        "miles_per_year": cost.miles_per_year,
        "fuel_unreliable": cost.fuel_unreliable,
        "no_cost_reason": cost.no_cost_reason,
        "sentences": _cost_sentences(cost, years, texts),
    }
    parts = price_part, model_part, record_part, cost_part
    return Result(
        car,
        _verdict(price, record, config),
        *parts,
        reasons=tuple(sentence for part in parts for sentence in part["sentences"]),
        limits=tuple(config["limits"]["texts"]),
    )


def rank(results: Sequence[Result], config: dict[str, Any]) -> list[Result]:
    """The results in display order, with the top picks marked. One result can be several."""

    def display_order(result: Result) -> tuple[int, bool, float]:
        cost = result.cost_per_year["mid"]
        return config["verdict_order"].index(result.verdict), cost is None, cost or 0

    ordered = sorted(results, key=display_order)
    eligible = [
        i
        for i, result in enumerate(ordered)
        if result.verdict in config["top_pick_verdicts"]
        and result.model_risk["label"] != config["more_defects_label"]
    ]
    costs = {i: ordered[i].cost_per_year["mid"] for i in eligible}
    ratios = {i: ordered[i].model_risk["ratio"] for i in eligible if not ordered[i].record["flags"]}
    winners = {
        "best_overall": eligible[0] if eligible else None,
        "cheapest_to_own": _lowest(costs),
        "lowest_risk": _lowest(ratios),
    }
    return [
        result._replace(
            top_picks=tuple(config["top_picks"][name] for name, winner in winners.items() if winner == i)
        )
        for i, result in enumerate(ordered)
    ]


def _lowest(values: dict[int, float | None]) -> int | None:
    """The key of the lowest value, the first one on a tie. None with fewer than two values to compare."""
    known = {key: value for key, value in values.items() if value is not None}
    return min(known, key=known.get) if len(known) >= 2 else None


def _verdict(price: PriceVerdict, record: CarRecord, config: dict[str, Any]) -> str:
    if record.status == "unknown" or price.position is None:
        return config["not_enough_data"]
    row = "flags" if record.status == "flags" else "clean"
    return config["verdicts"][row][price.position]


def _price_sentences(price: PriceVerdict, texts: dict[str, str]) -> list[str]:
    if price.position is None:
        return [texts["no_price"].format(reason=price.no_verdict_reason)]
    sentences = [
        texts["price"].format(
            n_similar=price.n_similar,
            asking=_whole(price.asking),
            position=price.position,
            p25=_whole(price.p25),
            p75=_whole(price.p75),
        )
    ]
    if price.unusually_cheap:
        sentences.append(texts["unusually_cheap"].format(gap=_whole(-price.gap * 100)))
    return sentences


def _model_sentences(model: ModelRecord, defect_rate: float | None, texts: dict[str, str]) -> list[str]:
    if model.no_record_reason:
        sentences = [texts["no_model"].format(reason=model.no_record_reason)]
    else:
        sentences = [
            texts["model"].format(label=model.label, ratio=f"{model.ratio:.2f}", tests=_whole(model.tests))
        ]
    if defect_rate is not None:
        sentences.append(texts["defect_rate"].format(rate=_whole(defect_rate * 100)))
    return sentences


def _record_sentence(record: CarRecord, texts: dict[str, str]) -> str:
    if record.status == "unknown":
        return texts["record_unknown"]
    if not record.flags:
        return texts["record_clean"]
    if len(record.flags) == 1:
        return texts["record_warning"]
    return texts["record_warnings"].format(count=len(record.flags))


def _cost_sentences(cost: CostToOwn, years: int, texts: dict[str, str]) -> list[str]:
    if cost.no_cost_reason:
        return [texts["no_cost"].format(reason=cost.no_cost_reason)]
    sentence = texts["cost"].format(mid=_whole(cost.per_year), low=_whole(cost.low), high=_whole(cost.high))
    if cost.fuel_unreliable:
        sentence += texts["cost_unreliable"]
    return [sentence, texts["cost_basis"].format(miles=_whole(cost.miles_per_year), years=years)]


def _whole(number: float) -> str:
    return f"{number:,.0f}"

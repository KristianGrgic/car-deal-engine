"""Layer 4: this car's record.

Reads the MOT history of one car and a few facts from its ad, and returns warning signs. Each
one has points, one plain sentence and one question for the seller. The sentences say what the
record shows, never why. Nothing is fetched here: the caller supplies the history.
Definitions: docs/PROJECT_BRIEF.md section 4. Starting values and texts: config/layer4.toml.
"""

import re
from collections.abc import Sequence
from datetime import date
from itertools import pairwise
from typing import Any, NamedTuple


class Defect(NamedTuple):
    kind: str  # "serious" (major or dangerous, also when fixed during the test), "advisory" or "minor"
    text: str
    group: str | None  # "brakes", "steering", "suspension", "structure", or None for anything else


class Test(NamedTuple):
    date: date
    passed: bool
    miles: int | None  # odometer reading in miles; None when there was no reading
    defects: tuple[Defect, ...]


class Ad(NamedTuple):
    miles: int | None
    days_listed: int | None
    price_cuts: int | None
    private_seller: bool | None


class Flag(NamedTuple):
    name: str
    points: int
    sentence: str
    question: str


class CarRecord(NamedTuple):
    status: str  # "flags", "minor concerns", "clean" or "unknown"
    points: int
    flags: tuple[Flag, ...]


def car_record(
    tests: Sequence[Test], ad: Ad | None, open_recall: bool | None, config: dict[str, Any]
) -> CarRecord:
    """The warning signs for one car.

    The caller leaves out retests: a retest would count here as a test of its own.
    """
    if not tests:
        return CarRecord("unknown", 0, ())
    if ad is None:
        ad = Ad(None, None, None, None)

    # On the same date a passed test comes after a failed one.
    history = sorted(tests, key=lambda test: (test.date, test.passed))
    last, recent = history[-1], history[-config["recent_tests"]:]
    readings = [test.miles for test in history if test.miles is not None]
    min_drop = config["mileage_drop_miles"]
    drops = [(earlier, later) for earlier, later in pairwise(readings) if earlier - later >= min_drop]
    only_errors = all(_looks_like_recording_error(earlier, later, config) for earlier, later in drops)

    # The order here is the order of the flags in the result.
    raised = {
        "mileage_drop": drops and not only_errors,
        "mileage_recording_error": drops and only_errors,
        "mileage_mismatch": readings and ad.miles is not None and readings[-1] - ad.miles >= min_drop,
        "structural_corrosion": _mentions_corrosion(recent, "serious", config),
        "corrosion_advisory": _mentions_corrosion(recent, "advisory", config),
        "repeated_advisory": any(
            _advisory_texts(earlier) & _advisory_texts(later) for earlier, later in pairwise(history)
        ),
        "recent_serious_fail": not last.passed
        and any(d.kind == "serious" and d.group in config["serious_fail_groups"] for d in last.defects),
        "open_recall": open_recall,
        "many_advisories": sum(d.kind == "advisory" for d in last.defects) >= config["many_advisories"],
        "test_gap": any(
            _more_than_months_apart(earlier.date, later.date, config["test_gap_months"])
            for earlier, later in pairwise(history)
        ),
        "stale_ad": ad.days_listed is not None
        and ad.price_cuts is not None
        and ad.days_listed > config["stale_days"]
        and ad.price_cuts >= config["stale_price_cuts"],
        "private_seller": ad.private_seller,
    }
    flags = tuple(Flag(name, **config["flags"][name]) for name, is_raised in raised.items() if is_raised)
    points = sum(flag.points for flag in flags)
    return CarRecord(_status(flags, points, config), points, flags)


def _status(flags: tuple[Flag, ...], points: int, config: dict[str, Any]) -> str:
    if points >= config["flags_total"] or any(flag.points == 3 for flag in flags):
        return "flags"
    return "clean" if points <= config["clean_total"] else "minor concerns"


def _looks_like_recording_error(earlier: int, later: int, config: dict[str, Any]) -> bool:
    """True for a switch from kilometres to miles, or for exactly one different digit."""
    # Rounded, because 1.639 - 1.609 is a hair above 0.03 in floating point.
    if later and round(abs(earlier / later - config["unit_ratio"]), 9) <= config["unit_ratio_tolerance"]:
        return True
    before, after = str(earlier), str(later)
    return len(before) == len(after) and sum(a != b for a, b in zip(before, after)) == 1


def _mentions_corrosion(tests: Sequence[Test], kind: str, config: dict[str, Any]) -> bool:
    """True if a word in the text of such a defect starts with one of the corrosion words."""
    return any(
        defect.kind == kind and re.search(rf"\b{word}", defect.text, re.IGNORECASE)
        for test in tests
        for defect in test.defects
        for word in config["corrosion_words"]
    )


def _advisory_texts(test: Test) -> set[str]:
    return {defect.text.strip().lower() for defect in test.defects if defect.kind == "advisory"}


def _more_than_months_apart(earlier: date, later: date, months: int) -> bool:
    apart = (later.year - earlier.year) * 12 + later.month - earlier.month
    return (apart, later.day) > (months, earlier.day)

"""Tests for Layer 4. All histories and ads here are SYNTHETIC, not real cars.

Expected points and dates are worked out by hand in the comments.
"""

import tomllib
from datetime import date
from pathlib import Path

import pytest

# Renamed on import: pytest tries to collect any class whose name starts with "Test".
from src.layers.layer4_car_record import Ad, CarRecord, Defect, Flag, car_record
from src.layers.layer4_car_record import Test as MotTest

CONFIG = tomllib.loads(Path("config/layer4.toml").read_text())
NO_AD = Ad(None, None, None, None)
TYRE = Defect("advisory", "Nearside front tyre worn close to legal limit", None)
CORRODED = "Offside rear suspension arm CORRODED and seriously weakened"
BRAKES = Defect("serious", "Brake pads below minimum thickness", "brakes")


def mot(year: int, miles: int | None = None, *defects: Defect, passed: bool = True) -> MotTest:
    """A test on 10 May of the year, so tests in years that follow each other leave no gap."""
    return MotTest(date(year, 5, 10), passed, miles, defects)


def yearly(*readings: int | None) -> list[MotTest]:
    """One passed test without defects per reading, one year apart."""
    return [mot(2020 + index, miles) for index, miles in enumerate(readings)]


def advisories(count: int) -> list[Defect]:
    return [Defect("advisory", f"Advisory number {number}", None) for number in range(count)]


def result(tests: list[MotTest], ad: Ad | None = None, recall: bool | None = None, config: dict = CONFIG):
    """Status, points and flag names."""
    record = car_record(tests, ad, recall, config)
    return record.status, record.points, [flag.name for flag in record.flags]


CLEAN = ("clean", 0, [])
PLAIN_DROP = ("flags", 3, ["mileage_drop"])
RECORDING_ERROR = ("clean", 1, ["mileage_recording_error"])


@pytest.mark.parametrize("ad", [None, NO_AD._replace(private_seller=True)])
def test_no_tests_is_unknown(ad):
    assert car_record([], ad, None, CONFIG) == CarRecord("unknown", 0, ())


def test_clean_history():
    assert result(yearly(20000, 30000)) == CLEAN


@pytest.mark.parametrize(
    "readings, expected",
    [
        ((61200, 58900), PLAIN_DROP),  # 2,300 lower, ratio 1.039, three digits differ
        ((60500, 59500), PLAIN_DROP),  # exactly 1,000 lower, two digits differ
        ((60500, 59501), CLEAN),  # 999 lower
    ],
)
def test_mileage_drop(readings, expected):
    assert result(yearly(*readings)) == expected


@pytest.mark.parametrize(
    "readings, expected",
    [
        ((96540, 60000), RECORDING_ERROR),  # 1.609
        ((81950, 50000), RECORDING_ERROR),  # 1.639, exactly on the tolerance
        ((82000, 50000), PLAIN_DROP),  # 1.640, two digits differ
    ],
)
def test_unit_switch(readings, expected):
    assert result(yearly(*readings)) == expected


@pytest.mark.parametrize(
    "readings, expected",
    [
        ((61200, 51200), RECORDING_ERROR),  # only the first digit differs
        ((61200, 5120), PLAIN_DROP),  # five digits against four
        ((61200, 0), PLAIN_DROP),  # no ratio can be worked out
    ],
)
def test_one_wrong_digit(readings, expected):
    assert result(yearly(*readings)) == expected


def test_one_plain_drop_outweighs_a_recording_error():
    # 61,200 to 58,900 is a plain drop. 96,540 to 60,000 is a unit switch.
    assert result(yearly(61200, 58900, 96540, 60000)) == PLAIN_DROP


def test_test_without_reading_is_skipped():
    assert result(yearly(50000, None, 48000)) == PLAIN_DROP


@pytest.mark.parametrize(
    "readings, ad_miles, expected",
    [
        ((50000, 60000), 58000, ("flags", 3, ["mileage_mismatch"])),  # 2,000 lower
        ((50000, 60000), 59000, ("flags", 3, ["mileage_mismatch"])),  # exactly 1,000 lower
        ((50000, 60000), 59001, CLEAN),  # 999 lower
        # 500 below the newest reading, 10,500 below the highest. The drop itself is one wrong digit.
        ((70000, 60000), 59500, RECORDING_ERROR),
        ((60000, None), 58000, ("flags", 3, ["mileage_mismatch"])),  # compared with 60,000
        ((50000, 60000), None, CLEAN),
        ((None, None), 58000, CLEAN),  # nothing to compare with
    ],
)
def test_mileage_mismatch(readings, ad_miles, expected):
    assert result(yearly(*readings), NO_AD._replace(miles=ad_miles)) == expected


@pytest.mark.parametrize(
    "year, text, expected",
    [
        (2023, CORRODED, ("flags", 3, ["structural_corrosion"])),  # newest of four
        (2021, CORRODED, ("flags", 3, ["structural_corrosion"])),  # third newest
        (2020, CORRODED, CLEAN),  # oldest of four, outside the last three
        (2023, "Sill rusted through", ("flags", 3, ["structural_corrosion"])),
        (2023, "Sill excessively corroded", ("flags", 3, ["structural_corrosion"])),
        (2023, "Front thrust arm bush worn", CLEAN),  # "rust" inside a word
    ],
)
def test_structural_corrosion(year, text, expected):
    # The test is passed (fixed during the test), so recent_serious_fail stays out of it.
    defect = Defect("serious", text, "suspension")
    assert result([mot(y, None, *([defect] if y == year else [])) for y in range(2020, 2024)]) == expected


@pytest.mark.parametrize(
    "year, kind, text, expected",
    [
        (2023, "advisory", CORRODED, ("minor concerns", 2, ["corrosion_advisory"])),
        (2023, "minor", CORRODED, CLEAN),
        (2023, "advisory", "Front thrust arm bush worn", CLEAN),  # "rust" inside a word
        (2020, "advisory", "Surface rust on sill", CLEAN),  # oldest of four, outside the last three
    ],
)
def test_corrosion_advisory(year, kind, text, expected):
    defect = Defect(kind, text, "suspension")
    assert result([mot(y, None, *([defect] if y == year else [])) for y in range(2020, 2024)]) == expected


def test_repeated_advisory():
    again = TYRE._replace(text="NEARSIDE front tyre worn close to legal limit ")
    expected = ("minor concerns", 2, ["repeated_advisory"])
    assert result([mot(2022, None, TYRE), mot(2023, None, again)]) == expected


def test_old_repeated_advisory_still_counts():
    tests = [mot(2019, None, TYRE), mot(2020, None, TYRE), mot(2021), mot(2022), mot(2023)]
    assert result(tests) == ("minor concerns", 2, ["repeated_advisory"])


@pytest.mark.parametrize("kind", ["serious", "minor"])
def test_only_advisories_count_as_repeated(kind):
    defect = TYRE._replace(kind=kind)
    assert result([mot(2022, None, defect), mot(2023, None, defect)]) == CLEAN


def test_advisory_that_skips_a_test_is_not_repeated():
    assert result([mot(2021, None, TYRE), mot(2022), mot(2023, None, TYRE)]) == CLEAN


@pytest.mark.parametrize(
    "tests, expected",
    [
        ([mot(2022), mot(2023, None, BRAKES, passed=False)], ("minor concerns", 2, ["recent_serious_fail"])),
        ([mot(2022), mot(2023, None, BRAKES._replace(group=None), passed=False)], CLEAN),
        ([mot(2022), mot(2023, None, BRAKES._replace(kind="advisory"), passed=False)], CLEAN),
        ([mot(2022, None, BRAKES, passed=False), mot(2023)], CLEAN),  # not the last test
        ([mot(2022), mot(2023, None, BRAKES)], CLEAN),  # fixed during the test
    ],
)
def test_recent_serious_fail(tests, expected):
    assert result(tests) == expected


@pytest.mark.parametrize("group", ["steering", "suspension", "structure"])
def test_recent_serious_fail_in_the_other_groups(group):
    tests = [mot(2022), mot(2023, None, BRAKES._replace(group=group), passed=False)]
    assert result(tests) == ("minor concerns", 2, ["recent_serious_fail"])


def test_pass_on_the_same_day_comes_after_the_fail():
    failed, passed = mot(2023, None, BRAKES, passed=False), mot(2023)
    assert result([failed, passed]) == CLEAN
    assert result([passed, failed]) == CLEAN


@pytest.mark.parametrize(
    "recall, expected", [(True, ("minor concerns", 2, ["open_recall"])), (False, CLEAN), (None, CLEAN)]
)
def test_open_recall(recall, expected):
    assert result(yearly(20000, 30000), recall=recall) == expected


@pytest.mark.parametrize(
    "older, last, expected", [(0, 5, ("clean", 1, ["many_advisories"])), (0, 4, CLEAN), (5, 0, CLEAN)]
)
def test_many_advisories(older, last, expected):
    assert result([mot(2022, None, *advisories(older)), mot(2023, None, *advisories(last))]) == expected


def test_minor_defects_do_not_count_as_advisories():
    defects = [*advisories(4), Defect("minor", "Number plate lamp not working", None)]
    assert result([mot(2022), mot(2023, None, *defects)]) == CLEAN


@pytest.mark.parametrize(
    "first, second, expected",
    [
        (date(2023, 1, 10), date(2024, 7, 10), CLEAN),  # exactly 18 months
        (date(2023, 1, 10), date(2024, 7, 11), ("clean", 1, ["test_gap"])),
        (date(2023, 1, 10), date(2024, 8, 1), ("clean", 1, ["test_gap"])),  # 18 months and 22 days
        (date(2022, 8, 31), date(2024, 2, 29), CLEAN),  # 18 months: February has no day 31
        (date(2022, 8, 31), date(2024, 3, 1), ("clean", 1, ["test_gap"])),
    ],
)
def test_test_gap(first, second, expected):
    assert result([MotTest(day, True, None, ()) for day in (first, second)]) == expected


def test_early_gap_still_counts():
    # 24 months between the first two tests, then a test every year
    assert result([mot(2019), mot(2021), mot(2022), mot(2023)]) == ("clean", 1, ["test_gap"])


@pytest.mark.parametrize(
    "days, cuts, expected",
    [
        (61, 2, ("clean", 1, ["stale_ad"])),
        (60, 2, CLEAN),
        (90, 1, CLEAN),
        (None, 2, CLEAN),
        (61, None, CLEAN),
    ],
)
def test_stale_ad(days, cuts, expected):
    ad = NO_AD._replace(days_listed=days, price_cuts=cuts)
    assert result(yearly(20000, 30000), ad) == expected


@pytest.mark.parametrize(
    "ad, expected",
    [
        (NO_AD._replace(private_seller=True), ("clean", 1, ["private_seller"])),
        (NO_AD._replace(private_seller=False), CLEAN),
        (NO_AD, CLEAN),
        (None, CLEAN),
    ],
)
def test_private_seller(ad, expected):
    assert result(yearly(20000, 30000), ad) == expected


@pytest.mark.parametrize(
    "readings, private, recall, status, points",
    [
        ((20000, 30000), True, None, "clean", 1),
        ((20000, 30000), None, True, "minor concerns", 2),
        ((20000, 30000), True, True, "flags", 3),  # 1 + 2, no flag of 3 points
        ((61200, 58900), None, None, "flags", 3),  # one flag of 3 points
    ],
)
def test_status_limits(readings, private, recall, status, points):
    record = car_record(yearly(*readings), NO_AD._replace(private_seller=private), recall, CONFIG)
    assert (record.status, record.points) == (status, points)


def test_three_point_flag_gives_flags_below_the_total():
    # With a total of 4 needed, only the rule for a single 3-point flag can give this status.
    assert result(yearly(61200, 58900), config={**CONFIG, "flags_total": 4}) == PLAIN_DROP


def test_flag_appears_once():
    # Three plain drops: 61,200 to 58,900, 70,500 to 65,300 and 80,400 to 72,100
    assert result(yearly(61200, 58900, 70500, 65300, 80400, 72100)) == PLAIN_DROP


MIXED_HISTORY = [
    mot(2021, 61200),
    mot(2022, 58900),
    mot(2023, 66000, Defect("advisory", "Front subframe has surface rust", "structure")),
]


def test_order_and_content():
    record = car_record(MIXED_HISTORY, NO_AD._replace(private_seller=True), None, CONFIG)
    assert record == CarRecord(
        "flags",
        6,  # 3 + 2 + 1
        (
            Flag(
                "mileage_drop",
                3,
                "The mileage at one MOT test was lower than at the test before.",
                "Why is the mileage lower than at the earlier test?",
            ),
            Flag(
                "corrosion_advisory",
                2,
                "A recent MOT test noted corrosion or rust as an advisory.",
                "Has the corrosion been treated since the test?",
            ),
            Flag(
                "private_seller",
                1,
                "The seller is a private person, so dealer protections do not apply.",
                "Can you show proof that you are the registered keeper?",
            ),
        ),
    )


def test_tests_are_sorted_by_date():
    # Taken as given, the reversed history would end with the 2021 test, which did not fail.
    history = [*MIXED_HISTORY, mot(2024, 70000, BRAKES, passed=False)]
    expected = ("flags", 7, ["mileage_drop", "corrosion_advisory", "recent_serious_fail"])  # 3 + 2 + 2
    assert result(history) == expected
    assert result(history[::-1]) == expected


def test_drop_limit_comes_from_the_config():
    readings = yearly(60500, 59900)  # 600 lower, two digits differ
    assert result(readings) == CLEAN
    assert result(readings, config={**CONFIG, "mileage_drop_miles": 500}) == PLAIN_DROP


def test_points_come_from_the_config():
    seller = {**CONFIG["flags"]["private_seller"], "points": 3}
    config = {**CONFIG, "flags": {**CONFIG["flags"], "private_seller": seller}}
    ad = NO_AD._replace(private_seller=True)
    assert result(yearly(20000, 30000), ad, config=config) == ("flags", 3, ["private_seller"])

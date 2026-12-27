"""Tests for the bulk history reader. All data here is SYNTHETIC, not real DVSA records.

Expected histories and counts are worked out by hand.
"""

import tomllib
from datetime import date, datetime
from pathlib import Path

import duckdb
import pytest

from src.ingest.mot_histories import (
    build_family_histories,
    history_for,
    load_family_histories,
    load_histories,
    main,
)
from src.layers.layer3_model_risk import load_families

# Renamed on import: pytest tries to collect any class whose name starts with "Test".
from src.layers.layer4_car_record import Defect
from src.layers.layer4_car_record import Test as MotTest

TESTS_CONFIG = tomllib.loads(Path("config/layer3.toml").read_text())["tests"]
BULK_CONFIG = tomllib.loads(Path("config/layer4.toml").read_text())["bulk"]
FAMILIES = load_families(Path("src/joins/model_families.toml"))

BRAKES, TYRES, SPRING, NO_ADVISORY_TEXT, OTHER_CLASS, UNKNOWN, SILL = 1, 2, 3, 4, 5, 6, 7  # synthetic defect ids
# OTHER_CLASS is in the lookup for class 7 only. UNKNOWN is not in the lookup.
LOOKUP = (
    "rfr_id,test_class_id,test_item_id,rfr_desc,rfr_advisory_text,test_item_set_section_id\n"
    "1,4,11,too thin,wearing thin,20003\n"
    "1,7,11,wrong class,wrong class,20106\n"
    "2,4,12,below limit,close to limit,20449\n"
    "3,4,13,corroded and weakened,corroded,20218\n"
    '4,4,14,loose,"",20106\n'
    "5,7,11,wrong class,wrong class,20310\n"
    "7,4,15,corroded through,corroded,20310\n"
)
ITEM_GROUP = (
    "test_item_id,test_class_id,parent_id,test_item_set_section_id,item_name\n"
    "11,4,20003,20003,Brake pads\n11,7,20003,20003,Wrong class\n12,4,20449,20449,Tyre tread\n"
    "13,4,20218,20218,Coil spring\n14,4,20106,20106,Steering box\n15,4,20310,20310,Sill\n"
)
NO_LOCATION, NEARSIDE_FRONT, OFFSIDE_FRONT, REAR = 1, 25, 27, 9
LOCATIONS = (
    "id|lateral|longitudinal|vertical\n1|||\n9||Rear|\n25|Nearside|Front|\n27|Offside|Front|\n"
    "33|Offside|Front|Lower\n"
)
PADS_FAIL = Defect("serious", "Brake pads too thin", "brakes")
TREAD_ADVISORY = Defect("advisory", "Tyre tread close to limit", None)

DEFAULT_TEST = {
    "vehicle_id": 1,
    "test_date": date(2024, 6, 1),
    "test_class_id": 4,
    "test_type": "NT",
    "test_result": "P",
    "test_mileage": 50000,
    "completed_date": datetime(2024, 6, 1, 12),
    "make": "FORD",
    "model": "FIESTA",
    "first_use_date": date(2019, 3, 1),
}


@pytest.fixture
def con():
    with duckdb.connect() as connection:
        yield connection


@pytest.fixture
def write(con, tmp_path):
    """Write synthetic MOT files, one pair per list of tests. A test is a dict of changes to
    DEFAULT_TEST, plus `items`: a list of (defect id, type code) or (defect id, type code, location id).
    Returns the paths in the order that load_histories takes them."""

    def run(*files: list[dict]) -> tuple[Path, Path, Path, Path]:
        mot_dir = tmp_path / "mot"
        lookups = tmp_path / "detail.csv", tmp_path / "group.csv", tmp_path / "location.csv"
        for path, content in zip(lookups, (LOOKUP, ITEM_GROUP, LOCATIONS)):
            path.write_text(content)
        for kind in ("result", "item"):
            (mot_dir / f"test_{kind}").mkdir(parents=True)
        test_id = 0
        for number, tests in enumerate(files):
            con.execute(
                "CREATE OR REPLACE TEMP TABLE result (test_id BIGINT, vehicle_id BIGINT, test_date DATE, "
                "test_class_id INTEGER, test_type VARCHAR, test_result VARCHAR, test_mileage INTEGER, "
                "completed_date TIMESTAMP, make VARCHAR, model VARCHAR, first_use_date DATE)"
            )
            con.execute(
                "CREATE OR REPLACE TEMP TABLE item "
                "(test_id BIGINT, rfr_id INTEGER, rfr_type_code VARCHAR, "
                "mot_test_rfr_location_type_id INTEGER, completed_date TIMESTAMP)"
            )
            for changes in tests:
                test_id += 1
                row = {**DEFAULT_TEST, **changes}
                con.execute(
                    f"INSERT INTO result VALUES (?{', ?' * len(DEFAULT_TEST)})",
                    [test_id, *(row[name] for name in DEFAULT_TEST)],
                )
                for rfr_id, type_code, *location in row.get("items", []):
                    con.execute(
                        "INSERT INTO item VALUES (?, ?, ?, ?, ?)",
                        [test_id, rfr_id, type_code, *(location or [NO_LOCATION]), row["completed_date"]],
                    )
            for kind in ("result", "item"):
                con.table(kind).write_parquet(str(mot_dir / f"test_{kind}" / f"{number}.parquet"))
        return mot_dir, *lookups

    return run


@pytest.fixture
def histories(con, write):
    def run(*files: list[dict]) -> dict[int, list[MotTest]]:
        return load_histories(con, *write(*files), TESTS_CONFIG, BULK_CONFIG)

    return run


def test_history_of_one_car(histories):
    assert histories([
        {"test_mileage": 40000},
        {
            "test_date": date(2025, 5, 20),
            "test_result": "F",
            "test_mileage": 48000,
            "items": [(BRAKES, "F"), (TYRES, "A")],
        },
    ]) == {
        1: [
            MotTest(date(2024, 6, 1), True, 40000, ()),
            MotTest(date(2025, 5, 20), False, 48000, (PADS_FAIL, TREAD_ADVISORY)),
        ]
    }


@pytest.mark.parametrize(
    "type_code, expected",
    [
        ("F", (PADS_FAIL,)),
        ("P", (PADS_FAIL,)),
        ("A", (Defect("advisory", "Brake pads wearing thin", "brakes"),)),
        ("M", (Defect("minor", "Brake pads too thin", "brakes"),)),
        ("X", ()),
    ],
)
def test_type_code_gives_kind_and_wording(histories, type_code, expected):
    assert histories([{"items": [(BRAKES, type_code)]}])[1][0].defects == expected


def test_unknown_type_code_leaves_the_other_defects(histories):
    assert histories([{"items": [(TYRES, "X"), (BRAKES, "F")]}])[1][0].defects == (PADS_FAIL,)


def test_advisory_without_its_own_wording_uses_the_description(histories):
    assert histories([{"items": [(NO_ADVISORY_TEXT, "A")]}])[1][0].defects == (
        Defect("advisory", "Steering box loose", "steering"),
    )


@pytest.mark.parametrize("test_result, passed", [("P", True), ("PRS", True), ("F", False)])
def test_passed(histories, test_result, passed):
    assert histories([{"test_result": test_result}])[1][0].passed is passed


@pytest.mark.parametrize(
    "mileage, miles", [(None, None), (0, None), (1, 1), (499999, 499999), (500000, None), (500001, None)]
)
def test_miles(histories, mileage, miles):
    assert histories([{"test_mileage": mileage}])[1][0].miles == miles


def test_tests_that_are_left_out(histories):
    left_out = [{"test_type": "RT"}, {"test_class_id": 7}, {"test_result": "ABR"}]
    found = histories([
        {"vehicle_id": 1},
        *({"vehicle_id": 1, "test_mileage": 60000, **changes} for changes in left_out),
        *({"vehicle_id": 2 + number, **changes} for number, changes in enumerate(left_out)),
    ])
    assert found == {1: [MotTest(date(2024, 6, 1), True, 50000, ())]}


@pytest.mark.parametrize("rfr_id", [UNKNOWN, OTHER_CLASS])
def test_defect_that_is_not_in_the_lookup_for_class_4(histories, rfr_id):
    assert histories([{"test_result": "F", "items": [(rfr_id, "F", NEARSIDE_FRONT)]}]) == {
        1: [MotTest(date(2024, 6, 1), False, 50000, (Defect("serious", "", None),))]
    }


@pytest.mark.parametrize(
    "location, text",
    [
        (NEARSIDE_FRONT, "Coil spring corroded (Nearside Front)"),
        (OFFSIDE_FRONT, "Coil spring corroded (Offside Front)"),
        (REAR, "Coil spring corroded (Rear)"),
        (33, "Coil spring corroded (Offside Front Lower)"),
        (NO_LOCATION, "Coil spring corroded"),
        (None, "Coil spring corroded"),
    ],
)
def test_text_names_the_part_and_the_location(histories, location, text):
    assert histories([{"items": [(SPRING, "A", location)]}])[1][0].defects == (
        Defect("advisory", text, "suspension"),
    )


def on(day: date, **changes) -> dict:
    return {"test_date": day, "completed_date": datetime(day.year, day.month, day.day, 12), **changes}


FAILED = on(date(2024, 6, 1), test_result="F", items=[(BRAKES, "F")])
RETEST = on(date(2024, 6, 5), test_type="RT")


@pytest.mark.parametrize(
    "others, passed",
    [
        ([], [False]),
        ([RETEST], [True]),
        ([{**RETEST, "test_result": "PRS"}], [True]),
        ([{**RETEST, "test_result": "F"}], [False]),
        ([{**RETEST, "test_result": "F"}, on(date(2024, 6, 9), test_type="RT")], [True]),
        ([{**RETEST, "test_type": "ES"}], [False]),  # an appeal, not a retest
        ([on(date(2024, 5, 30), test_type="RT")], [False]),  # before the failed test
        # The retest is for the older test. The newer one has none.
        ([RETEST, on(date(2025, 6, 1), test_result="F")], [True, False]),
        # A normal test lies between the older test and the retest.
        ([on(date(2024, 6, 3), test_result="F"), RETEST], [False, True]),
        ([on(date(2024, 6, 3)), RETEST], [False, True]),
    ],
)
def test_passed_retest_counts_for_the_failed_test_just_before_it(histories, others, passed):
    found = histories([FAILED, *others])
    assert [test.passed for test in found[1]] == passed
    assert found[1][0].defects == (PADS_FAIL,)


def test_retest_of_another_car_does_not_count(histories):
    found = histories([FAILED, {**FAILED, "vehicle_id": 2}, {**RETEST, "vehicle_id": 2}])
    assert {car: [test.passed for test in tests] for car, tests in found.items()} == {1: [False], 2: [True]}


def test_oldest_test_comes_first(histories):
    found = histories([
        {"test_date": date(2025, 6, 1), "test_mileage": 4},
        {"test_date": date(2025, 5, 1), "test_mileage": 3},
        # Same date: the time of completion decides.
        {"test_mileage": 2, "completed_date": datetime(2024, 6, 1, 15)},
        {"test_mileage": 1, "completed_date": datetime(2024, 6, 1, 9)},
    ])
    assert [test.miles for test in found[1]] == [1, 2, 3, 4]


def test_sample_size_and_seed(con, write):
    paths = write([{"vehicle_id": number} for number in range(10)])

    def cars(sample_cars: int, sample_seed: int) -> set[int]:
        config = {**BULK_CONFIG, "sample_cars": sample_cars, "sample_seed": sample_seed}
        return set(load_histories(con, *paths, TESTS_CONFIG, config))

    assert len(cars(4, 1)) == 4
    assert cars(4, 1) == cars(4, 1)
    assert cars(4, 1) != cars(4, 2)
    assert cars(50, 1) == set(range(10))


def test_cars_with_many_tests_are_not_favoured(con, write):
    # Cars 0 to 9 have 30 tests each, cars 10 to 99 have one. A fair draw of 20 cars holds about 2 of the ten.
    paths = write([{"vehicle_id": car} for car in range(100) for _ in range(30 if car < 10 else 1)])
    config = {**BULK_CONFIG, "sample_cars": 20}
    found = load_histories(con, *paths, TESTS_CONFIG, config)
    assert len(found) == 20
    assert sum(car < 10 for car in found) <= 5


def test_car_without_a_valid_test_takes_no_place_in_the_sample(con, write):
    invalid = [{"test_type": "RT"}, {"test_class_id": 7}, {"test_result": "ABR"}]
    paths = write([
        *({"vehicle_id": car} for car in range(3)),
        *({"vehicle_id": 3 + car, **invalid[car % 3]} for car in range(30)),
    ])
    assert set(load_histories(con, *paths, TESTS_CONFIG, {**BULK_CONFIG, "sample_cars": 3})) == {0, 1, 2}


@pytest.mark.parametrize(
    "rfr_id, group",
    [(BRAKES, "brakes"), (NO_ADVISORY_TEXT, "steering"), (SPRING, "suspension"), (SILL, "structure")],
)
def test_defect_groups_of_the_real_config(histories, rfr_id, group):
    assert histories([{"items": [(rfr_id, "F")]}])[1][0].defects[0].group == group


def test_tests_of_one_car_in_two_files(histories):
    found = histories(
        [{"test_mileage": 40000, "items": [(BRAKES, "F")]}],
        [{"test_date": date(2025, 6, 1), "test_mileage": 48000, "items": [(TYRES, "A")]}],
    )
    assert [(test.miles, test.defects) for test in found[1]] == [
        (40000, (PADS_FAIL,)),
        (48000, (TREAD_ADVISORY,)),
    ]


@pytest.fixture
def printed(write, monkeypatch, capsys):
    """The lines that the command prints, with single spaces."""

    def run(tests: list[dict], *options: str) -> list[str]:
        names = ("--mot-dir", "--item-detail", "--item-group", "--location")
        arguments = [f"{name}={path}" for name, path in zip(names, write(tests))]
        monkeypatch.setattr("sys.argv", ["mot_histories", *arguments, *options])
        main()
        return [" ".join(line.split()) for line in capsys.readouterr().out.splitlines()]

    return run


def test_command_prints_the_counts(printed):
    later = date(2025, 6, 1)
    lines = printed([
        # Car 1: 61,200 then 58,900 miles, a plain drop. 3 points: flags.
        {"vehicle_id": 1, "test_mileage": 61200},
        {"vehicle_id": 1, "test_mileage": 58900, "test_date": later},
        # Car 2: a corrosion advisory. 2 points: minor concerns.
        {"vehicle_id": 2, "items": [(SPRING, "A")]},
        # Car 3: 96,540 then 60,000 miles, ratio 1.609, a recording error. 1 point: clean.
        {"vehicle_id": 3, "test_mileage": 96540},
        {"vehicle_id": 3, "test_mileage": 60000, "test_date": later},
        # Car 4: five tests, nothing to report: clean.
        *({"vehicle_id": 4, "test_date": date(2024, month, 1)} for month in (1, 3, 5, 7, 9)),
    ])
    assert [line for line in lines[1:] if line and not line.startswith("Cars")] == [
        "cars 4",
        "1 1 25.0%",
        "2 2 50.0%",
        "3 0 0.0%",
        "4 or more 1 25.0%",
        "flags 1 25.0%",
        "minor concerns 1 25.0%",
        "clean 2 50.0%",
        "mileage_drop 1 25.0%",
        "mileage_recording_error 1 25.0%",
        "mileage_mismatch 0 0.0%",
        "structural_corrosion 0 0.0%",
        "corrosion_advisory 1 25.0%",
        "repeated_advisory 0 0.0%",
        "recent_serious_fail 0 0.0%",
        "open_recall 0 0.0%",
        "many_advisories 0 0.0%",
        "test_gap 0 0.0%",
        "stale_ad 0 0.0%",
        "private_seller 0 0.0%",
    ]


def test_command_without_a_matching_car(printed):
    lines = printed([{"test_type": "RT"}])
    assert "cars 0" in lines
    counts = [line for line in lines[3:] if line and not line.startswith("Cars")]
    assert len(counts) == 19  # 4 rows for tests, 3 for status, 12 flags
    assert all(line.endswith(" 0 0.0%") for line in counts)


REGISTERED = date(2019, 6, 15)  # the year of first use in DEFAULT_TEST


@pytest.fixture
def build(con, write, tmp_path):
    """Build the family file from synthetic tests and open it for lookups.

    The rows are put in the wrong order first, so a lookup that leans on the order of the file fails."""

    def run(tests: list[dict]):
        out_path, reversed_path = tmp_path / "family_histories.parquet", tmp_path / "reversed.parquet"
        build_family_histories(con, *write(tests), FAMILIES, TESTS_CONFIG, BULK_CONFIG, out_path)
        rows = con.read_parquet(str(out_path)).order("vehicle_id DESC, completed_date DESC")
        rows.write_parquet(str(reversed_path))
        return load_family_histories(reversed_path)

    return run


def reading(vehicle_id: int, miles: int | None, **changes) -> dict:
    return {"vehicle_id": vehicle_id, "test_mileage": miles, **changes}


def picked_miles(families, miles: int, registered: date = REGISTERED) -> list[int | None]:
    """The readings of the history that a FIESTA ad gets. They tell the synthetic cars apart."""
    return [test.miles for test in history_for(families, "FIESTA", registered, miles)]


def test_family_history_is_the_history_of_load_histories(con, write, tmp_path):
    paths = write([
        on(date(2025, 5, 20), test_mileage=40000, items=[(TYRES, "A"), (SPRING, "M", REAR)]),
        on(date(2024, 6, 1), test_mileage=31000, test_result="F", items=[(BRAKES, "F")]),
    ])
    out_path = tmp_path / "family_histories.parquet"
    assert build_family_histories(con, *paths, FAMILIES, TESTS_CONFIG, BULK_CONFIG, out_path) == 1
    found = history_for(load_family_histories(out_path), "FIESTA", REGISTERED, 42000)
    assert found == [
        MotTest(date(2024, 6, 1), False, 31000, (PADS_FAIL,)),
        MotTest(
            date(2025, 5, 20),
            True,
            40000,
            (TREAD_ADVISORY, Defect("minor", "Coil spring corroded and weakened (Rear)", "suspension")),
        ),
    ]
    assert found == load_histories(con, *paths, TESTS_CONFIG, BULK_CONFIG)[1]


@pytest.mark.parametrize(
    "miles, expected", [(42000, [41000]), (41000, [41000]), (40999, [30000]), (29000, [])]
)
def test_highest_latest_reading_at_or_below_the_ad_is_picked(build, miles, expected):
    families = build([reading(1, 45000), reading(2, 30000), reading(3, 41000)])
    assert picked_miles(families, miles) == expected


def test_only_the_latest_reading_decides(build):
    # Car 1 had 41,000 miles once, but its latest reading is above the ad.
    families = build([
        reading(1, 41000), reading(1, 50000, **on(date(2025, 6, 1))), reading(2, 30000),
    ])
    assert picked_miles(families, 42000) == [30000]


def test_lowest_vehicle_id_wins_a_tie(build):
    families = build([
        reading(car, 41000, items=[(rfr_id, "F")]) for car, rfr_id in ((9, TYRES), (5, BRAKES), (7, SILL))
    ])
    for _ in range(5):
        assert history_for(families, "FIESTA", REGISTERED, 42000) == [
            MotTest(date(2024, 6, 1), True, 41000, (PADS_FAIL,))
        ]


def test_two_tests_on_one_day_go_by_completion_time(build):
    # The later test has the lower reading, so an ad with 40,500 miles fits only if that test is the latest.
    families = build([
        reading(1, 41000, completed_date=datetime(2024, 6, 1, 9)),
        reading(1, 40000, completed_date=datetime(2024, 6, 1, 15)),
    ])
    assert picked_miles(families, 40500) == [41000, 40000]


def test_cars_that_are_never_picked(build):
    families = build([
        reading(1, 41000, make="TOYOTA", model="YARIS"),
        reading(2, 41001, first_use_date=date(2018, 12, 31)),
        reading(3, 41002, first_use_date=date(2020, 1, 1)),
        # The latest test has no reading. The earlier one does not stand in for it.
        reading(4, 41003), reading(4, 0, **on(date(2025, 6, 1))),
        reading(5, 30000),
    ])
    assert picked_miles(families, 42000) == [30000]
    assert picked_miles(families, 42000, date(2018, 1, 1)) == [41001]
    assert [test.miles for test in history_for(families, "YARIS", REGISTERED, 42000)] == [41000]


@pytest.mark.parametrize(
    "make, model, belongs",
    [
        ("FORD", "FIESTA", True),
        ("FORD", "FIESTA ZETEC", True),
        ("FORD", "FIESTA VAN", False),
        ("FORD", "FIESTAVAL", False),
        ("VAUXHALL", "FIESTA", False),
    ],
)
def test_family_rule(build, make, model, belongs):
    families = build([reading(1, 41000, make=make, model=model)])
    assert picked_miles(families, 42000) == ([41000] if belongs else [])


def test_latest_test_decides_family_and_year(build):
    later = on(date(2025, 6, 1))
    families = build([
        # Car 1 was a van from 2018 at its first test. Car 2 became a van at its latest one.
        reading(1, 30000, model="FIESTA VAN", first_use_date=date(2018, 3, 1)), reading(1, 35000, **later),
        reading(2, 40000), reading(2, 41000, model="FIESTA VAN", **later),
    ])
    assert picked_miles(families, 42000) == [30000, 35000]
    assert picked_miles(families, 42000, date(2018, 6, 1)) == []


def test_passed_retest_counts_in_a_family_history(build):
    assert history_for(build([FAILED, RETEST]), "FIESTA", REGISTERED, 50000) == [
        MotTest(date(2024, 6, 1), True, 50000, (PADS_FAIL,))
    ]


@pytest.mark.parametrize(
    "family, registered, miles",
    [("FIESTA", None, 60000), ("FIESTA", REGISTERED, None), ("FOCUS", REGISTERED, 60000)],
)
def test_no_history_without_a_date_a_mileage_or_a_known_family(build, family, registered, miles):
    families = build([{}])
    assert history_for(families, "FIESTA", REGISTERED, 60000)
    assert history_for(families, family, registered, miles) == []


def test_command_builds_the_family_file(printed, tmp_path):
    out_path = tmp_path / "layer4" / "family_histories.parquet"
    lines = printed(
        [reading(1, 41000), reading(1, 48000, **on(date(2025, 6, 1))), reading(2, 30000),
         reading(3, 30000, model="FOCUS")],
        "--build", f"--output={out_path}",
    )
    assert len(lines) == 1 and lines[0].startswith("2 cars, ")
    assert picked_miles(load_family_histories(out_path), 50000) == [41000, 48000]

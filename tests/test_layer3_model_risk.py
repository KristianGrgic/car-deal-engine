"""Tests for Layer 3. All data here is SYNTHETIC, not real DVSA records.

Expected numbers are worked out by hand in the comments.
"""

from datetime import date
from pathlib import Path

import duckdb
import pytest

from src.layers.layer3_model_risk import (
    backtest,
    classify_tests,
    compute_baseline,
    compute_units,
    count_filters,
    group_tests,
    load_families,
    load_toml,
    main,
)

CONFIG = load_toml(Path("config/layer3.toml"))
FAMILIES = load_families(Path("src/joins/model_families.toml"))

BRAKES, LAMPS, UNKNOWN = 1, 2, 3  # synthetic defect ids. UNKNOWN is not in the lookup
STEERING, SUSPENSION, BODY, EMISSIONS = 4, 5, 6, 7
# The lamps defect is in a core group for class 7, so a join on rfr_id alone would be wrong.
LOOKUP = (
    "rfr_id,test_class_id,test_item_set_section_id\n1,4,20003\n2,4,20158\n2,7,20003\n"
    "4,4,20106\n5,4,20218\n6,4,20310\n7,4,20385\n"
)

DEFAULT_TEST = {
    "test_date": date(2024, 6, 1),
    "test_class_id": 4,
    "test_type": "NT",
    "test_result": "P",
    "test_mileage": 50000,
    "make": "FORD",
    "model": "FIESTA",
    "fuel_type": "PE",
    "cylinder_capacity": 1242,
    "first_use_date": date(2020, 1, 1),
}


@pytest.fixture
def con():
    with duckdb.connect() as connection:
        yield connection


@pytest.fixture
def write(con, tmp_path):
    """Write synthetic MOT files. A test is a dict of changes to DEFAULT_TEST, plus
    `items`: a list of (defect id, type code)."""

    def run(tests: list[dict]) -> tuple[Path, Path]:
        con.execute(
            "CREATE TEMP TABLE result (test_id BIGINT, test_date DATE, test_class_id INTEGER, test_type VARCHAR, "
            "test_result VARCHAR, test_mileage INTEGER, make VARCHAR, model VARCHAR, fuel_type VARCHAR, "
            "cylinder_capacity INTEGER, first_use_date DATE)"
        )
        con.execute("CREATE TEMP TABLE item (test_id BIGINT, rfr_id INTEGER, rfr_type_code VARCHAR)")
        for test_id, changes in enumerate(tests):
            row = {**DEFAULT_TEST, **changes}
            con.execute(
                f"INSERT INTO result VALUES (?{', ?' * len(DEFAULT_TEST)})",
                [test_id, *(row[name] for name in DEFAULT_TEST)],
            )
            for rfr_id, type_code in row.get("items", []):
                con.execute("INSERT INTO item VALUES (?, ?, ?)", [test_id, rfr_id, type_code])
        for name in ("result", "item"):
            folder = tmp_path / "mot" / f"test_{name}"
            folder.mkdir(parents=True)
            con.table(name).write_parquet(str(folder / "202406.parquet"))
        lookup = tmp_path / "lookup.csv"
        lookup.write_text(LOOKUP)
        return tmp_path / "mot", lookup

    return run


@pytest.fixture
def groups_for(con, write):
    def run(tests: list[dict]) -> duckdb.DuckDBPyRelation:
        mot_dir, lookup = write(tests)
        return group_tests(con, classify_tests(con, mot_dir, CONFIG), mot_dir, lookup, CONFIG)

    return run


def by_model(groups: duckdb.DuckDBPyRelation, *columns: str) -> dict[str, tuple]:
    """{model: values}. The tests below give every synthetic test its own model name."""
    return {row[0]: row[1:] for row in groups.select(", ".join(("model", *columns))).fetchall()}


def test_each_filter_drops_its_row_and_valid_rows_stay(con, write):
    mot_dir, lookup = write([
        {"model": "VALID"},
        {"model": "VALID PRS", "test_result": "PRS"},
        {"model": "VALID MILEAGE 1", "test_mileage": 1},
        {"model": "VALID MILEAGE 499999", "test_mileage": 499999},
        {"model": "VALID FIRST DAY", "first_use_date": date(2024, 6, 1)},
        {"model": "CLASS 7", "test_class_id": 7},
        {"model": "RETEST", "test_type": "RT"},
        {"model": "ABORTED", "test_result": "ABR"},
        {"model": "MILEAGE 0", "test_mileage": 0},
        {"model": "MILEAGE BLANK", "test_mileage": None},
        {"model": "MILEAGE 500000", "test_mileage": 500000},
        {"model": "UNKNOWN DATE", "first_use_date": date(1971, 1, 1)},
        {"model": "BLANK DATE", "first_use_date": None},
        {"model": "USED AFTER TEST", "first_use_date": date(2024, 6, 2)},
    ])
    classified = classify_tests(con, mot_dir, CONFIG)

    assert set(by_model(group_tests(con, classified, mot_dir, lookup, CONFIG))) == {
        "VALID", "VALID PRS", "VALID MILEAGE 1", "VALID MILEAGE 499999", "VALID FIRST DAY"
    }
    assert {(year, reason): tests for year, reason, tests in count_filters(con, classified).fetchall()} == {
        (2024, None): 5,
        (2024, "test class"): 1,
        (2024, "test type"): 1,
        (2024, "test result"): 1,
        (2024, "no mileage reading"): 2,
        (2024, "mileage too high"): 1,
        (2024, "first use date unknown"): 2,
        (2024, "first use after test"): 1,
    }


def test_age_changes_on_the_anniversary(groups_for):
    first_use = date(2020, 3, 10)
    groups = groups_for([
        {"model": "DAY BEFORE", "first_use_date": first_use, "test_date": date(2024, 3, 9)},
        {"model": "ANNIVERSARY", "first_use_date": first_use, "test_date": date(2024, 3, 10)},
    ])
    assert by_model(groups, "age") == {"DAY BEFORE": (3,), "ANNIVERSARY": (4,)}


def test_mileage_bands(groups_for):
    bands = {19999: 0, 20000: 20000, 159999: 140000, 160000: 160000, 499999: 160000}
    groups = groups_for([{"model": str(mileage), "test_mileage": mileage} for mileage in bands])
    assert by_model(groups, "mileage_band") == {str(mileage): (band,) for mileage, band in bands.items()}


def test_fuel_names_map_to_codes(groups_for):
    fuels = {"HYBRID ELECTRIC (CLEAN)": "HY", "ELECTRIC": "EL", "HY": "HY", "DI": "DI"}
    groups = groups_for([{"model": name, "fuel_type": name} for name in fuels])
    assert by_model(groups, "fuel") == {name: (code,) for name, code in fuels.items()}


def test_engine_bucket_rounds_to_nearest_100_and_halves_round_up(groups_for):
    # 1150 and 1250 are both exact halves: rounding to the nearest even number would give 1200 for both.
    buckets = {1242: 1200, 1250: 1300, 1150: 1200, 0: None, None: None}
    groups = groups_for([{"model": str(cc), "cylinder_capacity": cc} for cc in buckets])
    assert by_model(groups, "engine_bucket") == {str(cc): (bucket,) for cc, bucket in buckets.items()}


def test_serious_flags(groups_for):
    groups = groups_for([
        {"model": "ADVISORY AND MINOR", "items": [(BRAKES, "A"), (BRAKES, "M")]},
        {"model": "LAMPS FAIL", "items": [(LAMPS, "F")]},
        {"model": "BRAKES PRS", "items": [(BRAKES, "P")]},
        {"model": "BRAKES FAIL", "items": [(BRAKES, "F")]},
        {"model": "STEERING FAIL", "items": [(STEERING, "F")]},
        {"model": "SUSPENSION FAIL", "items": [(SUSPENSION, "F")]},
        {"model": "BODY FAIL", "items": [(BODY, "F")]},
        {"model": "EMISSIONS FAIL", "items": [(EMISSIONS, "F")]},
        {"model": "THREE FAILS", "items": [(BRAKES, "F"), (BRAKES, "F"), (LAMPS, "F")]},
        {"model": "LAMPS FAIL, BRAKES ADVISORY", "items": [(LAMPS, "F"), (BRAKES, "A")]},
        {"model": "UNKNOWN DEFECT FAIL", "items": [(UNKNOWN, "F")]},
        {"model": "NO ITEMS"},
    ])
    assert by_model(groups, "tests", "serious_any", "serious_core") == {
        "ADVISORY AND MINOR": (1, 0, 0),
        "LAMPS FAIL": (1, 1, 0),
        "BRAKES PRS": (1, 1, 1),
        "BRAKES FAIL": (1, 1, 1),
        "STEERING FAIL": (1, 1, 1),
        "SUSPENSION FAIL": (1, 1, 1),
        "BODY FAIL": (1, 1, 1),
        "EMISSIONS FAIL": (1, 1, 1),
        "THREE FAILS": (1, 1, 1),  # one test counts once, however many defects it has
        "LAMPS FAIL, BRAKES ADVISORY": (1, 1, 0),
        "UNKNOWN DEFECT FAIL": (1, 1, 0),
        "NO ITEMS": (1, 0, 0),
    }


def test_baseline_is_the_rate_per_cell_over_all_cars(con, groups_for):
    groups = groups_for([
        # One cell (age 4, 40,000 to 59,999 miles, petrol), four cars of different makes.
        {"items": [(BRAKES, "F")]},
        {"make": "KIA", "model": "RIO", "items": [(LAMPS, "F")]},
        {"make": "KIA", "model": "CEED"},
        {"make": "BMW", "model": "320I", "test_mileage": 59999},
        # Same car, but the next year is its own cell.
        {"test_date": date(2025, 6, 1), "first_use_date": date(2021, 1, 1)},
    ])
    assert compute_baseline(con, groups).fetchall() == [
        # year, age, band, fuel, tests, serious_core, serious_any, p_core = 1/4, p_any = 2/4
        (2024, 4, 40000, "PE", 4, 1, 2, 0.25, 0.5),
        (2025, 4, 40000, "PE", 1, 0, 0, 0.0, 0.0),
    ]


def test_unit_numbers_use_the_baseline_of_each_tests_own_cell(con, groups_for):
    young = {"first_use_date": date(2021, 1, 1), "test_mileage": 10000}
    worn = {**young, "test_mileage": 110000}  # same age as young, other mileage band
    old = {"first_use_date": date(2014, 1, 1), "test_mileage": 110000}
    next_year = {"test_date": date(2025, 6, 1), "first_use_date": date(2022, 1, 1), "test_mileage": 10000}
    other = {"make": "KIA", "model": "RIO"}
    diesel = {"fuel_type": "DI"}
    brakes, lamps = {"items": [(BRAKES, "F")]}, {"items": [(LAMPS, "F")]}
    groups = groups_for([
        # Young petrol cell: 10 tests, 2 core, 3 any. p_core = 0.2, p_any = 0.3
        {**young, **brakes}, young, young, young,
        {**young, **other, **brakes}, {**young, **other, **lamps}, *[{**young, **other}] * 4,
        # Worn petrol cell: 2 tests, 1 core, 1 any. p_core = p_any = 0.5
        {**worn, **brakes}, {**worn, **other},
        # Old petrol cell: 5 tests, 2 core, 2 any. p_core = p_any = 0.4
        {**old, **brakes}, {**old, **brakes}, *[{**old, **other}] * 3,
        # Young diesel cell: 5 tests, 1 core, 1 any. p_core = p_any = 0.2. The diesel Fiesta has O = 0
        {**young, **diesel, "model": "FOCUS", **brakes}, {**young, **diesel, "model": "FOCUS"},
        {**young, **diesel}, *[{**young, **diesel, **other}] * 2,
        # Young hybrid cell: 1 test, not serious. p = 0, so the hybrid Fiesta has E = 0
        {**young, "fuel_type": "HY"},
        # Young petrol cell of 2025: 2 tests, 1 core, 1 any. p_core = p_any = 0.5
        {**next_year, **brakes}, {**next_year, **other},
    ])
    units = compute_units(con, groups, compute_baseline(con, groups), FAMILIES, CONFIG)

    # R_make 2024 = (4 petrol Fiestas + 1 Focus) / (2.1 + 2 x 0.2 + 0.2 + 0) = 5 / 2.7 = 1.851852
    columns = "year, fuel, tests, O_core, E_core, R_core, R_make_core, R_adj_core, low_core, high_core"
    assert units.select(columns).fetchall() == [
        # Nothing observed: R = 0 without a range. R_adj = (0 + 50 x 1.851852) / (0.2 + 50)
        pytest.approx((2024, "DI", 1, 0, 0.2, 0.0, 1.851852, 1.844474, None, None)),
        # Nothing expected: no ratio and no range. R_adj = (0 + 50 x 1.851852) / (0 + 50)
        pytest.approx((2024, "HY", 1, 0, 0.0, None, 1.851852, 1.851852, None, None)),
        # E = 4 x 0.2 + 1 x 0.5 + 2 x 0.4. R = 4 / 2.1. R_adj = (4 + 50 x 1.851852) / (2.1 + 50)
        # Range 1.904762 x exp(+-1.96 / sqrt 4), and exp(0.98) = 2.664456
        pytest.approx((2024, "PE", 7, 4, 2.1, 1.904762, 1.851852, 1.853984, 0.714878, 5.075155)),
        # 2025 on its own: R = R_make = 1 / 0.5. Range 2 x exp(+-1.96 / 1), and exp(1.96) = 7.099327
        pytest.approx((2025, "PE", 1, 1, 0.5, 2.0, 2.0, 2.0, 0.281717, 14.198654)),
    ]
    # All defect groups: E = 4 x 0.3 + 1 x 0.5 + 2 x 0.4. R = 4 / 2.5
    # R_make = 5 / (2.5 + 2 x 0.2 + 0.2 + 0) = 5 / 3.1. R_adj = (4 + 50 x 1.612903) / (2.5 + 50)
    # Range 1.6 x exp(+-1.96 / sqrt 4), and exp(0.98) = 2.664456
    petrol_2024 = units.filter("year = 2024 AND fuel = 'PE'")
    assert petrol_2024.select("O_any, E_any, R_any, R_make_any, R_adj_any, low_any, high_any").fetchall() == [
        pytest.approx((4, 2.5, 1.6, 1.612903, 1.612289, 0.600498, 4.263130))
    ]


def test_family_entry_with_a_missing_key_is_an_error(tmp_path):
    path = tmp_path / "families.toml"
    path.write_text('[[families]]\nmake = "FORD"\nfamily = "FIESTA"\n')
    with pytest.raises(ValueError, match="FIESTA.* has no exclude"):
        load_families(path)


def test_family_rule(con, groups_for):
    names = [
        ("FORD", "FIESTA"), ("FORD", "FIESTA TREND TURBO"),
        ("FORD", "FIESTA VAN"), ("FORD", "FIESTA COURIER"), ("FORD", "FIESTAX"), ("KIA", "FIESTA"),
        ("VAUXHALL", "CORSA"), ("VAUXHALL", "CORSA VAN"), ("VAUXHALL", "CORSAVAN"),
        ("TOYOTA", "YARIS ICON"), ("TOYOTA", "YARIS GR SPORT HEV CVT"),
        ("TOYOTA", "YARIS CROSS DESIGN"), ("TOYOTA", "YARIS VERSO"),
        ("VOLKSWAGEN", "GOLF GTI"),
        ("VOLKSWAGEN", "GOLF SV"), ("VOLKSWAGEN", "GOLF PLUS"),
        ("VOLKSWAGEN", "GOLF SPORTSVAN"), ("VOLKSWAGEN", "GOLF CADDY"),
        ("NISSAN", "QASHQAI +2"),
    ]
    groups = groups_for([{"make": make, "model": model} for make, model in names])
    units = compute_units(con, groups, compute_baseline(con, groups), FAMILIES, CONFIG)
    assert units.select("make, family, tests").fetchall() == [
        ("FORD", "FIESTA", 2), ("TOYOTA", "YARIS", 2), ("VAUXHALL", "CORSA", 1), ("VOLKSWAGEN", "GOLF", 1)
    ]


def test_score_thresholds_and_labels(con):
    fewer, same, more = "fewer defects than similar cars", "about the same", "more defects than similar cars"
    # Each synthetic unit has its own engine bucket. The baseline rate is 0.1, so E = tests / 10.
    cases = {
        # bucket: (tests, O, has_score, label)
        100: (99, 50, False, None),  # too few tests
        200: (1000, 9, False, None),  # too few serious tests
        300: (1000, 70, True, fewer),  # R 0.70, high 0.70 x exp(1.96 / sqrt 70) = 0.885
        400: (1000, 80, True, fewer),  # R exactly 0.80, high 0.996
        500: (1000, 130, True, more),  # R 1.30, low 1.30 x exp(-1.96 / sqrt 130) = 1.095
        600: (1000, 125, True, more),  # R exactly 1.25, low 1.049
        700: (100, 13, True, same),  # R 1.30, but low is 0.755. Also exactly the minimum tests
        800: (200, 15, True, same),  # R 0.75, but high is 1.244
        900: (1000, 95, True, same),  # R 0.95
        1000: (1000, 10, True, fewer),  # R 0.10. Exactly the minimum serious tests
    }
    rows = ", ".join(
        f"(2024, 'FORD', 'FIESTA', 4, 0, 'PE', {bucket}, {tests}, {o}, {o})"
        for bucket, (tests, o, _, _) in cases.items()
    )
    groups = con.sql(
        f"SELECT * FROM (VALUES {rows}) t(year, make, model, age, mileage_band, fuel, engine_bucket, "
        "tests, serious_core, serious_any)"
    )
    baseline = con.sql(
        "SELECT 2024 AS year, 4 AS age, 0 AS mileage_band, 'PE' AS fuel, 0.1::DOUBLE AS p_core, 0.1::DOUBLE AS p_any"
    )
    config = {**CONFIG, "score": {**CONFIG["score"], "min_tests": 100, "min_observed": 10}}
    units = compute_units(con, groups, baseline, FAMILIES, config)

    expected = [(bucket, has_score, label) for bucket, (_, _, has_score, label) in cases.items()]
    assert units.select("engine_bucket, has_score_core, label_core").fetchall() == expected
    assert units.select("engine_bucket, has_score_any, label_any").fetchall() == expected


def units_with_ratios(con, rows: list[tuple]) -> duckdb.DuckDBPyRelation:
    """Synthetic Ford units from (year, family, fuel, engine bucket, R_core, has_score_core)."""
    values = ", ".join(
        f"({year}, 'FORD', '{family}', '{fuel}', {bucket or 'NULL'}, {ratio}, {score})"
        for year, family, fuel, bucket, ratio, score in rows
    )
    return con.sql(
        f"SELECT * FROM (VALUES {values}) t(year, make, family, fuel, engine_bucket, R_core, has_score_core)"
    )


def test_backtest_spearman_over_units_scored_in_both_years(con):
    units = units_with_ratios(con, [
        # Four units. The last three differ from each other only in fuel or family.
        # Ranks 2024: 1, 2, 3, 4. Ranks 2025: 1, 3, 2, 4. Sum of squared differences = 2.
        (2024, "FIESTA", "PE", None, 0.7, True), (2025, "FIESTA", "PE", None, 0.8, True),
        (2024, "FIESTA", "PE", 1000, 0.9, True), (2025, "FIESTA", "PE", 1000, 1.2, True),
        (2024, "FIESTA", "DI", 1000, 1.1, True), (2025, "FIESTA", "DI", 1000, 1.0, True),
        (2024, "FOCUS", "PE", 1000, 1.3, True), (2025, "FOCUS", "PE", 1000, 1.4, True),
        # Left out: a score in one year only.
        (2024, "FIESTA", "PE", 1600, 0.1, True), (2025, "FIESTA", "PE", 1600, 9.0, False),
        (2024, "FIESTA", "PE", 1800, 9.0, False), (2025, "FIESTA", "PE", 1800, 0.1, True),
        (2024, "FIESTA", "PE", 2000, 9.0, True),
    ])
    # 1 - 6 x 2 / (4 x (16 - 1)) = 0.8
    assert backtest(con, units) == (4, pytest.approx(0.8))


def test_backtest_gives_equal_ratios_the_average_rank(con):
    rows = [
        (2024, 1000, 1.0), (2024, 1200, 2.0), (2024, 1400, 2.0), (2024, 1600, 9.0),
        (2025, 1000, 1.0), (2025, 1200, 1.0), (2025, 1400, 5.0), (2025, 1600, 9.0),
    ]
    units = units_with_ratios(con, [(year, "FIESTA", "PE", bucket, ratio, True) for year, bucket, ratio in rows])
    # Ranks 1, 2.5, 2.5, 4 against 1.5, 1.5, 3, 4: 3.75 / sqrt(4.5 x 4.5) = 0.833333.
    # The uneven ratios make a correlation of the raw values, or of ranks without the average, differ.
    assert backtest(con, units) == (4, pytest.approx(0.833333))


def test_command_writes_both_tables_and_prints_a_summary(con, write, tmp_path, monkeypatch, capsys):
    mot_dir, lookup = write([{"items": [(BRAKES, "F")]}, {"test_mileage": 0}])
    output = tmp_path / "layer3"
    config = tmp_path / "layer3.toml"  # real config with tiny score thresholds, so the one unit is printed
    config.write_text(
        Path("config/layer3.toml").read_text()
        .replace("min_tests = 20000", "min_tests = 1").replace("min_observed = 100", "min_observed = 1")
    )
    monkeypatch.setattr("sys.argv", [
        "layer3", "--mot-dir", str(mot_dir), "--item-detail", str(lookup), "--output-dir", str(output),
        "--config", str(config),
    ])
    main()

    assert con.read_parquet(str(output / "baseline.parquet")).columns == [
        "year", "age", "mileage_band", "fuel", "tests", "serious_core", "serious_any", "p_core", "p_any"
    ]
    per_outcome = ("O", "E", "R", "R_make", "R_adj", "low", "high", "has_score", "label")
    units = con.read_parquet(str(output / "units.parquet"))
    assert units.columns == [
        "year", "make", "family", "fuel", "engine_bucket", "tests",
        *(f"{name}_{outcome}" for outcome in ("core", "any") for name in per_outcome),
    ]
    assert units.select("family, tests, O_core").fetchall() == [("FIESTA", 1, 1)]
    printed = capsys.readouterr().out
    assert "removed: no mileage reading" in printed
    # One test, serious, in its own cell: O = 1, E = 1, R = 1.
    assert "FORD FIESTA PE 1200" in printed and "about the same" in printed
    assert "0 units, Spearman rank correlation not available" in printed

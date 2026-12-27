"""Read MOT histories of single cars from the anonymous bulk files, in the input shape of Layer 4.

A lookup by number plate is not available (docs/decisions.md, decision 18). The bulk files hold
real histories per made-up vehicle_id. This module reads them for a random sample of cars and
prints how often each Layer 4 warning fires, to check the rules and their starting values.
A history holds normal tests only. `passed` means passed at the test or at its retest.

It also stands in for the lookup (decision 27): `--build` writes the histories of the model
families to one file, and `history_for` picks the history of a similar car for an ad.

Run from the repo root: .venv/bin/python -m src.ingest.mot_histories [--build]
"""

import argparse
import tomllib
from collections import Counter
from datetime import date
from pathlib import Path
from typing import Any

import duckdb
from duckdb import DuckDBPyConnection, DuckDBPyRelation

from src.layers.layer3_model_risk import load_families
from src.layers.layer4_car_record import CarRecord, Defect, Test, car_record

TESTS_KEYS = ("class_id", "types", "results", "mileage_above", "mileage_below")
DEFECT_KEYS = ("serious_types", "advisory_types", "minor_types", "retest_types")
TEST_COLUMNS = "test_date, passed, miles, defects"

# An open database with the view `family_histories`.
type FamilyHistories = DuckDBPyConnection


def _read_histories(
    con: DuckDBPyConnection,
    mot_dir: Path,
    item_detail_csv: Path,
    item_group_csv: Path,
    location_csv: Path,
    tests_config: dict[str, Any],
    bulk_config: dict[str, Any],
    chosen_cars: str,
    chosen_cars_params: dict[str, Any],
) -> DuckDBPyRelation:
    """One row per normal test of the chosen cars, in no order.

    `chosen_cars` is a query on `normal_tests` with one row per car: its vehicle_id and any
    columns to repeat on each of its tests.
    A failed test counts as passed when the car passed a retest before its next normal test.
    """
    return con.sql(
        f"""
        -- NOT MATERIALIZED: this is every test in the files, and each use needs only a part of it.
        WITH class_tests AS NOT MATERIALIZED (
            SELECT *, test_result IN ('P', 'PRS') AS passed
            FROM read_parquet($results_path) WHERE test_class_id = $class_id
        ),
        normal_tests AS (
            SELECT
                vehicle_id, test_id, test_date, completed_date, passed, make, model, first_use_date,
                CASE WHEN test_mileage > $mileage_above AND test_mileage < $mileage_below
                    THEN test_mileage END AS miles
            FROM class_tests
            WHERE list_contains($types, test_type) AND list_contains($results, test_result)
        ),
        chosen_cars AS ({chosen_cars}),
        chosen_tests AS (FROM normal_tests SEMI JOIN chosen_cars USING (vehicle_id)),
        passed_retests AS (
            SELECT vehicle_id, completed_date
            FROM class_tests SEMI JOIN chosen_cars USING (vehicle_id)
            WHERE passed AND list_contains($retest_types, test_type)
        ),
        -- ASOF picks the last normal test before each retest, so a retest never counts for an older one.
        passed_at_retest AS (
            SELECT test_id
            FROM passed_retests ASOF JOIN chosen_tests
                ON passed_retests.vehicle_id = chosen_tests.vehicle_id
                AND passed_retests.completed_date > chosen_tests.completed_date
        ),
        lookup AS (
            SELECT rfr_id, rfr_desc, rfr_advisory_text, detail.test_item_set_section_id, item_name
            FROM read_csv($item_detail) detail
            LEFT JOIN read_csv($item_group) USING (test_item_id, test_class_id)
            WHERE test_class_id = $class_id
        ),
        locations AS (
            SELECT
                id AS mot_test_rfr_location_type_id,
                concat_ws(' ', "lateral", longitudinal, vertical) AS location  -- LATERAL is an SQL keyword
            FROM read_csv($location, delim = '|')
        ),
        defects AS (
            SELECT
                test_id, rfr_id,
                CASE
                    WHEN list_contains($serious_types, rfr_type_code) THEN 'serious'
                    WHEN list_contains($advisory_types, rfr_type_code) THEN 'advisory'
                    WHEN list_contains($minor_types, rfr_type_code) THEN 'minor'
                END AS kind,
                -- rfr_desc is the wording of a failure. An advisory has its own, milder wording.
                coalesce(CASE WHEN kind = 'advisory' THEN rfr_advisory_text END, rfr_desc) AS wording,
                -- Location 1 has an empty name: no location.
                CASE WHEN wording IS NULL THEN ''
                    ELSE concat_ws(' ', item_name, wording, '(' || nullif(location, '') || ')') END AS text,
                map($group_ids, $group_names)[test_item_set_section_id] AS group_name
            FROM read_parquet($items_path) SEMI JOIN chosen_tests USING (test_id)
            LEFT JOIN lookup USING (rfr_id)
            LEFT JOIN locations USING (mot_test_rfr_location_type_id)
            WHERE kind IS NOT NULL
        ),
        defects_per_test AS (
            SELECT
                test_id,
                list(struct_pack(kind, text, "group" := group_name) ORDER BY rfr_id, kind, text) AS defects
            FROM defects GROUP BY test_id
        )
        SELECT
            chosen_cars.*, test_date, completed_date,
            passed OR test_id IN (FROM passed_at_retest) AS passed, miles, coalesce(defects, []) AS defects
        FROM chosen_tests JOIN chosen_cars USING (vehicle_id) LEFT JOIN defects_per_test USING (test_id)
        """,
        params={
            **chosen_cars_params,
            **{name: tests_config[name] for name in TESTS_KEYS},
            **{name: bulk_config[name] for name in DEFECT_KEYS},
            "group_ids": [int(group_id) for group_id in bulk_config["groups"]],
            "group_names": list(bulk_config["groups"].values()),
            "results_path": str(mot_dir / "test_result" / "*.parquet"),
            "items_path": str(mot_dir / "test_item" / "*.parquet"),
            "item_detail": str(item_detail_csv),
            "item_group": str(item_group_csv),
            "location": str(location_csv),
        },
    )


def _to_test(test_date: date, passed: bool, miles: int | None, defects: list[dict[str, Any]]) -> Test:
    return Test(test_date, passed, miles, tuple(Defect(**defect) for defect in defects))


def load_histories(
    con: DuckDBPyConnection,
    mot_dir: Path,
    item_detail_csv: Path,
    item_group_csv: Path,
    location_csv: Path,
    tests_config: dict[str, Any],
    bulk_config: dict[str, Any],
) -> dict[int, list[Test]]:
    """{vehicle_id: normal tests, oldest first} for a repeatable random sample of cars."""
    # Sorting by a hash gives the same cars on every run. USING SAMPLE does not promise that here.
    sampled_cars = """
        SELECT vehicle_id FROM normal_tests
        GROUP BY vehicle_id ORDER BY hash(vehicle_id, $sample_seed) LIMIT $sample_cars
    """
    rows = _read_histories(
        con, mot_dir, item_detail_csv, item_group_csv, location_csv, tests_config, bulk_config,
        sampled_cars, {name: bulk_config[name] for name in ("sample_seed", "sample_cars")},
    )
    histories: dict[int, list[Test]] = {}
    ordered = rows.order("vehicle_id, test_date, completed_date")
    for vehicle_id, *test in ordered.select(f"vehicle_id, {TEST_COLUMNS}").fetchall():
        histories.setdefault(vehicle_id, []).append(_to_test(*test))
    return histories


def build_family_histories(
    con: DuckDBPyConnection,
    mot_dir: Path,
    item_detail_csv: Path,
    item_group_csv: Path,
    location_csv: Path,
    families: list[dict[str, Any]],
    tests_config: dict[str, Any],
    bulk_config: dict[str, Any],
    out_path: Path,
) -> int:
    """Write every history of the model families to one file. Returns the number of cars.

    The latest normal test of a car decides its family, year of first use and reading.
    """
    # The family rule is the one in compute_units of src/layers/layer3_model_risk.py. Change both together.
    family_cars = """
        SELECT vehicle_id, family, year(latest.first_use_date) AS first_use_year, latest.miles AS latest_miles
        FROM (
            SELECT
                vehicle_id,
                arg_max(struct_pack(make, model, first_use_date, miles), (test_date, completed_date)) AS latest
            FROM normal_tests GROUP BY vehicle_id
        )
        JOIN (SELECT unnest($families, recursive := true)) families ON latest.make = families.make
        WHERE (latest.model = family OR starts_with(latest.model, family || ' '))
            AND NOT list_contains(exclude, split_part(substr(latest.model, length(family) + 2), ' ', 1))
    """
    rows = _read_histories(
        con, mot_dir, item_detail_csv, item_group_csv, location_csv, tests_config, bulk_config,
        family_cars, {"families": families},
    )
    # In this order, a lookup reads only the few parts of the file that can hold the car.
    ordered = rows.order("family, first_use_year, latest_miles, vehicle_id, test_date, completed_date")
    ordered.write_parquet(str(out_path), compression="zstd")
    count = "SELECT count(DISTINCT vehicle_id) FROM read_parquet(?)"
    return con.execute(count, [str(out_path)]).fetchall()[0][0]


def load_family_histories(path: Path) -> FamilyHistories:
    """Open the file of build_family_histories for history_for. The rows stay on disk."""
    histories = duckdb.connect()
    histories.read_parquet(str(path)).create_view("family_histories")
    return histories


def history_for(
    histories: FamilyHistories, family: str, registered: date | None, miles: int | None
) -> list[Test]:
    """The tests, oldest first, of the similar car that stands in for the car of an ad (decision 27).

    It has the same family and year of first use, and the highest latest reading that is not above `miles`.
    Empty when there is no such car, or when `registered` or `miles` is missing.
    """
    if registered is None or miles is None:
        return []
    car = histories.execute(
        """
        SELECT family, first_use_year, latest_miles, vehicle_id FROM family_histories
        WHERE family = ? AND first_use_year = ? AND latest_miles <= ?
        ORDER BY latest_miles DESC, vehicle_id LIMIT 1
        """,
        [family, registered.year, miles],
    ).fetchone()
    if car is None:
        return []
    rows = histories.execute(
        f"""
        SELECT {TEST_COLUMNS} FROM family_histories
        WHERE family = ? AND first_use_year = ? AND latest_miles = ? AND vehicle_id = ?
        ORDER BY test_date, completed_date
        """,
        car,
    ).fetchall()
    return [_to_test(*row) for row in rows]


def print_summary(
    config: dict[str, Any], histories: dict[int, list[Test]], records: list[CarRecord]
) -> None:
    lengths = Counter(min(len(tests), 4) for tests in histories.values())
    statuses = Counter(record.status for record in records)
    flags = Counter(flag.name for record in records for flag in record.flags)

    def print_row(label: str, cars: int) -> None:
        print(f"{label:<32}{cars:>10,}{cars / max(len(records), 1):>9.1%}")

    print("Layer 4 rules on a random sample of anonymous MOT histories.\n")
    print(f"{'cars':<32}{len(records):>10,}")
    print("\nCars by number of normal tests")
    for number, label in ((1, "1"), (2, "2"), (3, "3"), (4, "4 or more")):
        print_row(label, lengths[number])
    print("\nCars by status")
    for status in ("flags", "minor concerns", "clean"):
        print_row(status, statuses[status])
    print("\nCars by flag (no ad and no recall data here, so the flags that need them stay at 0)")
    for name in config["flags"]:
        print_row(name, flags[name])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mot-dir", type=Path, default=Path("data/processed/mot"))
    parser.add_argument(
        "--item-detail", type=Path, default=Path("data/raw/dvsa-docs/dft_item_detail_extract.csv")
    )
    parser.add_argument(
        "--item-group", type=Path, default=Path("data/raw/dvsa-docs/dft_item_group_extract.csv")
    )
    parser.add_argument(
        "--location", type=Path, default=Path("data/raw/dvsa-docs/lookup/mdr_rfr_location.csv")
    )
    parser.add_argument("--config", type=Path, default=Path("config/layer4.toml"))
    parser.add_argument("--tests-config", type=Path, default=Path("config/layer3.toml"))
    parser.add_argument("--build", action="store_true", help="write the histories of the model families")
    parser.add_argument(
        "--output", type=Path, default=Path("data/processed/layer4/family_histories.parquet")
    )
    args = parser.parse_args()
    config = tomllib.loads(args.config.read_text())
    tests_config = tomllib.loads(args.tests_config.read_text())["tests"]

    paths = args.mot_dir, args.item_detail, args.item_group, args.location
    with duckdb.connect() as con:
        if args.build:
            families = load_families(Path("src/joins/model_families.toml"))
            args.output.parent.mkdir(parents=True, exist_ok=True)
            cars = build_family_histories(con, *paths, families, tests_config, config["bulk"], args.output)
            print(f"{cars:,} cars, {args.output.stat().st_size / 1e6:,.1f} MB: {args.output}")
            return
        histories = load_histories(con, *paths, tests_config, config["bulk"])
    records = [car_record(tests, None, None, config) for tests in histories.values()]
    print_summary(config, histories, records)


if __name__ == "__main__":
    main()

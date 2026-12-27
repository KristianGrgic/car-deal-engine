"""Read MOT histories of single cars from the anonymous bulk files, in the input shape of Layer 4.

A lookup by number plate is not available (docs/decisions.md, decision 18). The bulk files hold
real histories per made-up vehicle_id. This module reads them for a random sample of cars and
prints how often each Layer 4 warning fires, to check the rules and their starting values.
A history holds normal tests only. `passed` means passed at the test or at its retest.

Run from the repo root: .venv/bin/python -m src.ingest.mot_histories
"""

import argparse
import tomllib
from collections import Counter
from pathlib import Path
from typing import Any

import duckdb
from duckdb import DuckDBPyConnection

from src.layers.layer4_car_record import CarRecord, Defect, Test, car_record

TESTS_KEYS = ("class_id", "types", "results", "mileage_above", "mileage_below")


def load_histories(
    con: DuckDBPyConnection,
    mot_dir: Path,
    item_detail_csv: Path,
    item_group_csv: Path,
    location_csv: Path,
    tests_config: dict[str, Any],
    bulk_config: dict[str, Any],
) -> dict[int, list[Test]]:
    """{vehicle_id: normal tests, oldest first} for a repeatable random sample of cars.

    A failed test counts as passed when the car passed a retest before its next normal test.
    """
    rows = con.execute(
        """
        -- NOT MATERIALIZED: this is every test in the files, and each use needs only a part of it.
        WITH class_tests AS NOT MATERIALIZED (
            SELECT *, test_result IN ('P', 'PRS') AS passed
            FROM read_parquet($results_path) WHERE test_class_id = $class_id
        ),
        normal_tests AS (
            SELECT
                vehicle_id, test_id, test_date, completed_date, passed,
                CASE WHEN test_mileage > $mileage_above AND test_mileage < $mileage_below
                    THEN test_mileage END AS miles
            FROM class_tests
            WHERE list_contains($types, test_type) AND list_contains($results, test_result)
        ),
        -- Sorting by a hash gives the same cars on every run. USING SAMPLE does not promise that here.
        sampled_cars AS (
            SELECT vehicle_id FROM normal_tests
            GROUP BY vehicle_id ORDER BY hash(vehicle_id, $sample_seed) LIMIT $sample_cars
        ),
        sampled_tests AS (FROM normal_tests SEMI JOIN sampled_cars USING (vehicle_id)),
        passed_retests AS (
            SELECT vehicle_id, completed_date
            FROM class_tests SEMI JOIN sampled_cars USING (vehicle_id)
            WHERE passed AND list_contains($retest_types, test_type)
        ),
        -- ASOF picks the last normal test before each retest, so a retest never counts for an older one.
        passed_at_retest AS (
            SELECT test_id
            FROM passed_retests ASOF JOIN sampled_tests
                ON passed_retests.vehicle_id = sampled_tests.vehicle_id
                AND passed_retests.completed_date > sampled_tests.completed_date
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
            FROM read_parquet($items_path) SEMI JOIN sampled_tests USING (test_id)
            LEFT JOIN lookup USING (rfr_id)
            LEFT JOIN locations USING (mot_test_rfr_location_type_id)
            WHERE kind IS NOT NULL
        ),
        defects_per_test AS (
            SELECT test_id, list((kind, text, group_name) ORDER BY rfr_id, kind, text) AS defects
            FROM defects GROUP BY test_id
        )
        SELECT
            vehicle_id, test_date, passed OR test_id IN (FROM passed_at_retest) AS passed, miles,
            coalesce(defects, [])
        FROM sampled_tests LEFT JOIN defects_per_test USING (test_id)
        ORDER BY vehicle_id, test_date, completed_date
        """,
        {
            **{name: tests_config[name] for name in TESTS_KEYS},
            **{name: value for name, value in bulk_config.items() if name != "groups"},
            "group_ids": [int(group_id) for group_id in bulk_config["groups"]],
            "group_names": list(bulk_config["groups"].values()),
            "results_path": str(mot_dir / "test_result" / "*.parquet"),
            "items_path": str(mot_dir / "test_item" / "*.parquet"),
            "item_detail": str(item_detail_csv),
            "item_group": str(item_group_csv),
            "location": str(location_csv),
        },
    ).fetchall()
    histories: dict[int, list[Test]] = {}
    for vehicle_id, test_date, passed, miles, defects in rows:
        test = Test(test_date, passed, miles, tuple(Defect(*defect) for defect in defects))
        histories.setdefault(vehicle_id, []).append(test)
    return histories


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
    args = parser.parse_args()
    config = tomllib.loads(args.config.read_text())
    tests_config = tomllib.loads(args.tests_config.read_text())["tests"]

    with duckdb.connect() as con:
        histories = load_histories(
            con, args.mot_dir, args.item_detail, args.item_group, args.location, tests_config, config["bulk"]
        )
    records = [car_record(tests, None, None, config) for tests in histories.values()]
    print_summary(config, histories, records)


if __name__ == "__main__":
    main()

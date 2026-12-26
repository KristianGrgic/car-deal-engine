"""Layer 3: MOT defect record versus similar cars.

Counts how often each car model records a serious MOT defect, compared with cars of the
same age, mileage band and fuel. Definitions: docs/PROJECT_BRIEF.md section 4 and
docs/decisions.md. Starting values: config/layer3.toml.

Run from the repo root: .venv/bin/python -m src.layers.layer3_model_risk
"""

import argparse
import statistics
import tomllib
from pathlib import Path
from typing import Any, NamedTuple

import duckdb
from duckdb import DuckDBPyConnection, DuckDBPyRelation

OUTCOMES = ("core", "any")


class Backtest(NamedTuple):
    units: int
    spearman: float | None


def load_toml(path: Path) -> dict[str, Any]:
    with path.open("rb") as file:
        return tomllib.load(file)


def load_families(path: Path) -> list[dict[str, Any]]:
    families = load_toml(path)["families"]
    for entry in families:
        # Without `exclude`, the SQL in compute_units would drop the whole family silently.
        missing = {"make", "family", "exclude"} - entry.keys()
        if missing:
            raise ValueError(f"{path}: family entry {entry} has no {', '.join(sorted(missing))}")
    return families


def classify_tests(con: DuckDBPyConnection, mot_dir: Path, config: dict[str, Any]) -> DuckDBPyRelation:
    """Every test, with `removed_by` = the first filter that drops it, or NULL if it is counted."""
    return con.sql(
        """
        SELECT *, year(test_date) AS year,
            CASE
                WHEN (test_class_id = $class_id) IS NOT TRUE THEN 'test class'
                WHEN list_contains($types, test_type) IS NOT TRUE THEN 'test type'
                WHEN list_contains($results, test_result) IS NOT TRUE THEN 'test result'
                WHEN (test_mileage > $mileage_above) IS NOT TRUE THEN 'no mileage reading'
                WHEN test_mileage >= $mileage_below THEN 'mileage too high'
                WHEN (first_use_date <> $unknown_first_use_date) IS NOT TRUE THEN 'first use date unknown'
                WHEN first_use_date > test_date THEN 'first use after test'
            END AS removed_by
        FROM read_parquet($path)
        """,
        params={**config["tests"], "path": str(mot_dir / "test_result" / "*.parquet")},
    )


def count_filters(con: DuckDBPyConnection, classified: DuckDBPyRelation) -> DuckDBPyRelation:
    """Tests per year and filter. `removed_by` is NULL for the tests that are counted."""
    return con.sql("SELECT year, removed_by, count(*) AS tests FROM classified GROUP BY ALL ORDER BY ALL")


def group_tests(
    con: DuckDBPyConnection,
    classified: DuckDBPyRelation,
    mot_dir: Path,
    item_detail_csv: Path,
    config: dict[str, Any],
) -> DuckDBPyRelation:
    """Counted tests and serious tests per year, make, model, engine bucket and cell.

    Everything after this step is a sum over tests, so the groups replace the single tests.
    The groups are stored in the temporary table `test_groups`.
    """
    con.execute(
        """
        CREATE OR REPLACE TEMP TABLE test_groups AS
        WITH serious AS (
            SELECT test_id, bool_or(list_contains($core_group_ids, test_item_set_section_id)) AS is_core
            FROM read_parquet($items)
            LEFT JOIN (FROM read_csv($item_detail) WHERE test_class_id = $class_id) USING (rfr_id)
            WHERE list_contains($item_types, rfr_type_code)
            GROUP BY test_id
        )
        SELECT
            year, make, model,
            date_sub('year', first_use_date, test_date) AS age,
            least(test_mileage // $mileage_band_width * $mileage_band_width, $mileage_band_top) AS mileage_band,
            coalesce(map($fuel_names, $fuel_codes)[fuel_type], fuel_type) AS fuel,
            -- Exact halves round up: 1250 cc becomes 1300.
            (round(nullif(cylinder_capacity, 0) / $engine_bucket_cc) * $engine_bucket_cc)::INTEGER AS engine_bucket,
            count(*) AS tests,
            count(*) FILTER (is_core) AS serious_core,
            count(serious.test_id) AS serious_any
        FROM classified LEFT JOIN serious USING (test_id)
        WHERE removed_by IS NULL
        GROUP BY ALL
        """,
        {
            **config["groups"],
            **config["serious"],
            "fuel_names": list(config["fuel_aliases"].keys()),
            "fuel_codes": list(config["fuel_aliases"].values()),
            "class_id": config["tests"]["class_id"],
            "items": str(mot_dir / "test_item" / "*.parquet"),
            "item_detail": str(item_detail_csv),
        },
    )
    return con.table("test_groups")


def compute_baseline(con: DuckDBPyConnection, groups: DuckDBPyRelation) -> DuckDBPyRelation:
    """Share of serious tests per cell (year, age, mileage band, fuel), over all cars."""
    return con.sql(
        """
        SELECT
            year, age, mileage_band, fuel,
            sum(tests)::BIGINT AS tests,
            sum(serious_core)::BIGINT AS serious_core,
            sum(serious_any)::BIGINT AS serious_any,
            sum(serious_core) / sum(tests) AS p_core,
            sum(serious_any) / sum(tests) AS p_any
        FROM groups
        GROUP BY year, age, mileage_band, fuel
        ORDER BY year, age, mileage_band, fuel
        """
    )


def compute_units(
    con: DuckDBPyConnection,
    groups: DuckDBPyRelation,
    baseline: DuckDBPyRelation,
    families: list[dict[str, Any]],
    config: dict[str, Any],
) -> DuckDBPyRelation:
    """Observed against expected serious tests per year and model unit, for the listed families."""

    def per_outcome(template: str) -> str:
        return ", ".join(template.replace("{x}", outcome) for outcome in OUTCOMES)

    return con.sql(
        f"""
        WITH expected AS (
            SELECT g.*, {per_outcome("g.tests * b.p_{x} AS expected_{x}")}
            FROM groups g JOIN baseline b USING (year, age, mileage_band, fuel)
        ),
        makes AS (
            SELECT year, make, {per_outcome("sum(serious_{x}) / sum(expected_{x}) AS R_make_{x}")}
            FROM expected GROUP BY year, make
        ),
        families AS (SELECT unnest($families, recursive := true)),
        counts AS (
            SELECT
                year, make, family, fuel, engine_bucket, sum(tests)::BIGINT AS tests,
                {per_outcome("sum(serious_{x})::BIGINT AS O_{x}, sum(expected_{x}) AS E_{x}")}
            FROM expected JOIN families USING (make)
            WHERE (model = family OR starts_with(model, family || ' '))
                AND NOT list_contains(exclude, split_part(substr(model, length(family) + 2), ' ', 1))
            GROUP BY year, make, family, fuel, engine_bucket
        )
        -- nullif: a unit with nothing expected has no ratio, one with nothing observed has no range.
        SELECT
            year, make, family, fuel, engine_bucket, tests,
            {per_outcome('''
                O_{x}, E_{x}, O_{x} / nullif(E_{x}, 0) AS R_{x}, R_make_{x},
                (O_{x} + $k * R_make_{x}) / (E_{x} + $k) AS R_adj_{x},
                R_{x} * exp(-$range_z / sqrt(nullif(O_{x}, 0))) AS low_{x},
                R_{x} * exp($range_z / sqrt(nullif(O_{x}, 0))) AS high_{x},
                tests >= $min_tests AND O_{x} >= $min_observed AS has_score_{x},
                CASE
                    WHEN NOT has_score_{x} THEN NULL
                    WHEN R_{x} <= $fewer_at_or_below AND high_{x} < 1 THEN 'fewer defects than similar cars'
                    WHEN R_{x} >= $more_at_or_above AND low_{x} > 1 THEN 'more defects than similar cars'
                    ELSE 'about the same'
                END AS label_{x}''')}
        FROM counts JOIN makes USING (year, make)
        ORDER BY year, make, family, fuel, engine_bucket
        """,
        params={**config["score"], "families": families},
    )


def backtest(con: DuckDBPyConnection, units: DuckDBPyRelation) -> Backtest:
    """Spearman rank correlation of R_core between 2024 and 2025, for units with a score in both."""
    pairs = con.sql(
        """
        SELECT max(R_core) FILTER (year = 2024) AS r_2024, max(R_core) FILTER (year = 2025) AS r_2025
        FROM units
        WHERE has_score_core
        GROUP BY make, family, fuel, engine_bucket
        HAVING r_2024 IS NOT NULL AND r_2025 IS NOT NULL
        """
    ).fetchall()
    if len(pairs) < 2:
        return Backtest(len(pairs), None)
    return Backtest(len(pairs), statistics.correlation(*zip(*pairs), method="ranked"))


def print_summary(
    config: dict[str, Any], filters: DuckDBPyRelation, units: DuckDBPyRelation, result: Backtest
) -> None:
    print(f"MOT defect record versus similar cars. Test class {config['tests']['class_id']} only.\n")
    for year, removed_by, tests in filters.fetchall():
        print(f"{year}  {'removed: ' + removed_by if removed_by else 'COUNTED':<32}{tests:>12,}")

    print("\nUnits with a score (core defect groups; R any = all defect groups)")
    print(
        f"{'year':<6}{'unit':<30}{'tests':>10}{'O':>9}{'E':>11}{'R':>7}{'R make':>8}{'R adj':>7}"
        f"{'95% range':>14}{'R any':>7}  label"
    )
    columns = (
        "year, make, family, fuel, engine_bucket, tests, "
        "O_core, E_core, R_core, R_make_core, R_adj_core, low_core, high_core, R_any, label_core"
    )
    for row in units.filter("has_score_core").select(columns).fetchall():
        year, make, family, fuel, bucket, tests, o, e, r, r_make, r_adj, low, high, r_any, label = row
        unit = f"{make} {family} {fuel} {'none' if bucket is None else bucket}"
        print(
            f"{year:<6}{unit:<30}{tests:>10,}{o:>9,}{e:>11,.1f}{r:>7.3f}{r_make:>8.3f}{r_adj:>7.3f}"
            f"{f'{low:.3f}-{high:.3f}':>14}{r_any:>7.3f}  {label}"
        )

    spearman = "not available" if result.spearman is None else f"{result.spearman:.3f}"
    print(f"\nBacktest 2024 against 2025: {result.units} units, Spearman rank correlation {spearman}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mot-dir", type=Path, default=Path("data/processed/mot"))
    parser.add_argument(
        "--item-detail", type=Path, default=Path("data/raw/dvsa-docs/dft_item_detail_extract.csv")
    )
    parser.add_argument("--config", type=Path, default=Path("config/layer3.toml"))
    parser.add_argument("--output-dir", type=Path, default=Path("data/processed/layer3"))
    args = parser.parse_args()
    config = load_toml(args.config)
    families = load_families(Path("src/joins/model_families.toml"))

    with duckdb.connect() as con:
        classified = classify_tests(con, args.mot_dir, config)
        groups = group_tests(con, classified, args.mot_dir, args.item_detail, config)
        baseline = compute_baseline(con, groups)
        units = compute_units(con, groups, baseline, families, config)
        args.output_dir.mkdir(parents=True, exist_ok=True)
        baseline.write_parquet(str(args.output_dir / "baseline.parquet"), compression="zstd")
        units.write_parquet(str(args.output_dir / "units.parquet"), compression="zstd")
        print_summary(config, count_filters(con, classified), units, backtest(con, units))


if __name__ == "__main__":
    main()

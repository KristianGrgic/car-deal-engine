"""The MOT record of the car model in an ad, or the reason why there is none.

Joins an ad of the price source to the model units of Layer 3. The two sources spell names
differently, so the join uses a hand-made table: src/joins/ad_names.toml. How the record is
made: docs/layer3-milestone1.md.
"""

from pathlib import Path
from typing import Any, NamedTuple

import duckdb


class ModelRecord(NamedTuple):
    ratio: float | None = None  # 1.0 means the same as similar cars
    low: float | None = None
    high: float | None = None
    label: str | None = None
    tests: int | None = None
    year: int | None = None  # the year of MOT data the record comes from
    no_record_reason: str | None = None  # None when there is a record


def load_units(path: Path) -> dict[tuple[str, str, int | None], ModelRecord]:
    """The records of the latest year in the file, by family, fuel and engine bucket.

    Units without a score are left out.
    """
    # Family names are unique across makes in this file, so the key needs no make.
    with duckdb.connect() as con:
        rows = con.execute(
            """
            SELECT family, fuel, engine_bucket, R_core, low_core, high_core, label_core, tests, year
            FROM read_parquet($path)
            WHERE has_score_core AND year = (SELECT max(year) FROM read_parquet($path))
            """,
            {"path": str(path)},
        ).fetchall()
    return {(family, fuel, bucket): ModelRecord(*record) for family, fuel, bucket, *record in rows}


def model_record(
    make: str | None,
    model: str | None,
    fuel: str | None,
    engine_litres: float | None,
    names: dict[str, Any],
    units: dict[tuple[str, str, int | None], ModelRecord],
    engine_bucket_cc: int,
) -> ModelRecord:
    """The MOT record for the make, model, fuel and engine size of an ad."""
    family = next(
        (
            entry["family"]
            for entry in names["families"]
            if entry["make"] == make and model in entry["models"]
        ),
        None,
    )
    if family is None:
        return ModelRecord(no_record_reason="model is not one of the covered families")
    if fuel not in names["fuels"]:
        return ModelRecord(no_record_reason="no model record yet for this fuel")
    if not engine_litres:
        return ModelRecord(no_record_reason="engine size missing")

    # Exact halves round up, as in Layer 3: 1250 cc becomes 1300. Python's round() does not do this.
    bucket = (round(engine_litres * 1000) + engine_bucket_cc // 2) // engine_bucket_cc * engine_bucket_cc
    too_few = ModelRecord(no_record_reason="too few MOT tests for this model and engine")
    return units.get((family, names["fuels"][fuel], bucket), too_few)

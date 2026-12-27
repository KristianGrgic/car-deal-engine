"""Tests for the join of an ad and its model's MOT record. All units here are SYNTHETIC, not real
DVSA results. The name tables are the real ones.
"""

import tomllib
from datetime import date
from pathlib import Path

import duckdb
import pytest

from src.joins.model_record import ModelRecord, defect_rate, load_baseline, load_units, model_record

NAMES = tomllib.loads(Path("src/joins/ad_names.toml").read_text())
FAMILIES = tomllib.loads(Path("src/joins/model_families.toml").read_text())
GROUPS = tomllib.loads(Path("config/layer3.toml").read_text())["groups"]
BUCKET_CC = GROUPS["engine_bucket_cc"]

FEWER, SAME, MORE = "fewer defects than similar cars", "about the same", "more defects than similar cars"
# year, family, fuel, engine_bucket, tests, R_core, low_core, high_core, has_score_core, label_core
ROWS = [
    (2024, "FIESTA", "PE", 1000, 41000, 1.5, 1.4, 1.6, True, MORE),
    (2024, "FIESTA", "PE", 1400, 42000, 1.1, 1.0, 1.2, True, SAME),  # only in the older year
    (2025, "FIESTA", "PE", 1000, 51000, 0.7, 0.65, 0.75, True, FEWER),
    (2025, "FIESTA", "PE", 1300, 52000, 0.9, 0.85, 0.95, True, SAME),
    (2025, "FIESTA", "PE", 1600, 53000, 1.3, 1.25, 1.35, True, MORE),
    (2025, "FIESTA", "DI", 1000, 56000, 1.4, 1.35, 1.45, True, MORE),
    (2025, "FIESTA", "DI", 1500, 900, 0.5, 0.3, 0.8, False, None),  # too few tests for a score
    (2025, "FIESTA", "EL", None, 54000, 0.6, 0.55, 0.65, True, FEWER),
    (2025, "GOLF", "PE", 2000, 55000, 0.61, 0.6, 0.62, True, FEWER),
]
FIESTA_1000 = ModelRecord(0.7, 0.65, 0.75, FEWER, 51000, 2025, None)
FIESTA_1300 = ModelRecord(0.9, 0.85, 0.95, SAME, 52000, 2025, None)
FIESTA_1600 = ModelRecord(1.3, 1.25, 1.35, MORE, 53000, 2025, None)
FIESTA_DIESEL = ModelRecord(1.4, 1.35, 1.45, MORE, 56000, 2025, None)

NOT_COVERED = "model is not one of the covered families"
NO_FUEL = "no model record yet for this fuel"
NO_ENGINE = "engine size missing"
TOO_FEW = "too few MOT tests for this model and engine"


@pytest.fixture
def units(tmp_path):
    path = tmp_path / "units.parquet"
    with duckdb.connect() as con:
        con.execute(
            "CREATE TABLE units (year BIGINT, family VARCHAR, fuel VARCHAR, "
            "engine_bucket INTEGER, tests BIGINT, R_core DOUBLE, low_core DOUBLE, high_core DOUBLE, "
            "has_score_core BOOLEAN, label_core VARCHAR)"
        )
        con.executemany("INSERT INTO units VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", ROWS)
        con.table("units").write_parquet(str(path))
    return load_units(path)


def record(units, make, model, fuel, engine_litres) -> ModelRecord:
    return model_record(make, model, fuel, engine_litres, NAMES, units, BUCKET_CC)


def no_record(reason: str) -> ModelRecord:
    return ModelRecord(
        ratio=None, low=None, high=None, label=None, tests=None, year=None, no_record_reason=reason
    )


def test_load_units_keeps_the_scored_units_of_the_latest_year(units):
    # The 2024 row of the first unit has ratio 1.5. An electric unit has no engine bucket.
    assert units == {
        ("FIESTA", "PE", 1000): FIESTA_1000,
        ("FIESTA", "PE", 1300): FIESTA_1300,
        ("FIESTA", "PE", 1600): FIESTA_1600,
        ("FIESTA", "DI", 1000): FIESTA_DIESEL,
        ("FIESTA", "EL", None): ModelRecord(0.6, 0.55, 0.65, FEWER, 54000, 2025, None),
        ("GOLF", "PE", 2000): ModelRecord(0.61, 0.6, 0.62, FEWER, 55000, 2025, None),
    }


def test_petrol_and_diesel_ads_get_their_own_record(units):
    # Same model and engine bucket, so only the fuel code tells the two units apart.
    assert record(units, "Ford", "Fiesta", "Diesel", 1.0) == FIESTA_DIESEL
    assert record(units, "Ford", "Fiesta", "Petrol", 1.0) == FIESTA_1000


def test_real_name_tables_lead_every_ad_name_to_its_family():
    # Written out here, because names read from the table would agree with any misspelling in it.
    ad_names = {
        ("Ford", "FIESTA"): ["Fiesta"],
        ("Volkswagen", "GOLF"): ["Golf", "Golf GTI", "Golf R", "Golf R32"],
        ("Vauxhall", "CORSA"): ["Corsa"],
        ("Nissan", "QASHQAI"): ["Qashqai"],
        ("Toyota", "YARIS"): ["Yaris"],
    }
    assert {(entry["make"], entry["family"]): entry["models"] for entry in NAMES["families"]} == ad_names
    assert {family for _, family in ad_names} <= {entry["family"] for entry in FAMILIES["families"]}

    # One unit per family, each with its own ratio.
    units = {
        (family, "PE", 1000): ModelRecord(ratio=number / 10)
        for number, (_, family) in enumerate(ad_names, start=1)
    }
    for (make, family), models in ad_names.items():
        for model in models:
            assert record(units, make, model, "Petrol", 1.0) == units[family, "PE", 1000], model


@pytest.mark.parametrize(
    "litres, expected",
    [
        (1.25, FIESTA_1300),  # 1,250 cc is an exact half and goes up
        (0.999, FIESTA_1000),
        (1.6, FIESTA_1600),
    ],
)
def test_engine_bucket(units, litres, expected):
    assert record(units, "Ford", "Fiesta", "Petrol", litres) == expected


@pytest.mark.parametrize(
    "make, model, fuel, litres, reason",
    [
        ("Ford", "Focus", "Petrol", 1.0, NOT_COVERED),
        ("Volkswagen", "Golf SV", "Petrol", 2.0, NOT_COVERED),
        ("Toyota", "Fiesta", "Petrol", 1.0, NOT_COVERED),  # right model, wrong make
        (None, "Fiesta", "Petrol", 1.0, NOT_COVERED),
        ("Ford", None, "Petrol", 1.0, NOT_COVERED),
        ("Ford", "Fiesta", "Petrol Electric Hybrid", 1.0, NO_FUEL),
        ("Ford", "Fiesta", "Electric", 1.0, NO_FUEL),
        ("Ford", "Fiesta", None, 1.0, NO_FUEL),
        ("Ford", "Fiesta", "Petrol", None, NO_ENGINE),
        ("Ford", "Fiesta", "Petrol", 0, NO_ENGINE),
        ("Ford", "Fiesta", "Petrol", 2.0, TOO_FEW),  # no unit for this engine bucket
        ("Ford", "Fiesta", "Petrol", 1.4, TOO_FEW),  # the unit exists only in the older year
        ("Ford", "Fiesta", "Diesel", 1.5, TOO_FEW),  # the unit has no score
        # Two reasons apply: the first in the order wins.
        ("Ford", "Focus", "Electric", 1.0, NOT_COVERED),
        ("Ford", "Fiesta", "Petrol Electric Hybrid", None, NO_FUEL),
    ],
)
def test_no_record(units, make, model, fuel, litres, reason):
    assert record(units, make, model, fuel, litres) == no_record(reason)


TODAY = date(2026, 12, 27)
REGISTERED = date(2019, 6, 15)  # 7 years old on TODAY
BASELINE = {
    ("PE", 6, 40000): 0.06,
    ("PE", 7, 20000): 0.05,
    ("PE", 7, 40000): 0.07,
    ("PE", 7, 60000): 0.09,
    ("PE", 7, 160000): 0.21,
    ("DI", 7, 40000): 0.08,
    ("HY", 7, 40000): 0.04,
}


def test_load_baseline_keeps_the_latest_year(tmp_path):
    path = tmp_path / "baseline.parquet"
    with duckdb.connect() as con:
        # serious_any and p_any differ from the core values, so a mix-up would show.
        con.execute(
            """
            COPY (
                SELECT * REPLACE (p_core::DOUBLE AS p_core, p_any::DOUBLE AS p_any) FROM (VALUES
                    (2024, 7, 40000, 'PE', 1000, 90, 300, 0.09, 0.30),
                    (2024, 8, 40000, 'PE', 1000, 95, 300, 0.095, 0.30),  -- only in the older year
                    (2025, 7, 40000, 'PE', 1000, 70, 200, 0.07, 0.20),
                    (2025, 7, 160000, 'DI', 1000, 210, 400, 0.21, 0.40)
                ) AS cells (year, age, mileage_band, fuel, tests, serious_core, serious_any, p_core, p_any)
            ) TO $path (FORMAT parquet)
            """,
            {"path": str(path)},
        )
    assert load_baseline(path) == {("PE", 7, 40000): 0.07, ("DI", 7, 160000): 0.21}


@pytest.mark.parametrize(
    "fuel, registered, miles, expected",
    [
        ("Petrol", REGISTERED, 42000, 0.07),  # age 7, band 40,000
        ("Diesel", REGISTERED, 42000, 0.08),
        ("Petrol", REGISTERED, 39999, 0.05),  # band 20,000
        ("Petrol", REGISTERED, 40000, 0.07),
        ("Petrol", REGISTERED, 60000, 0.09),
        ("Petrol", REGISTERED, 170000, 0.21),  # top band
        ("Petrol", REGISTERED, 230000, 0.21),
        ("Petrol", date(2019, 12, 27), 42000, 0.07),  # turns 7 today
        ("Petrol", date(2019, 12, 28), 42000, 0.06),  # turns 7 tomorrow
        ("Petrol Electric Hybrid", REGISTERED, 42000, None),
        (None, REGISTERED, 42000, None),
        ("Petrol", None, 42000, None),
        ("Petrol", REGISTERED, None, None),
        ("Diesel", REGISTERED, 90000, None),  # no such cell
    ],
)
def test_defect_rate(fuel, registered, miles, expected):
    assert defect_rate(fuel, registered, miles, TODAY, NAMES, BASELINE, GROUPS) == expected

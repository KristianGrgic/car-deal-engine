"""The SYNTHETIC engine, ad and price source that the engine and interface tests share."""

import shutil
from pathlib import Path

import duckdb
import pytest

from src.api.engine import load_engine
from src.ingest.marketcheck import MarketCheckError

LISTING = {
    "price": 8995,
    "miles": 42000,
    "vehicle_registration_date": "2019-06-15",
    "seller_type": "dealer",
    "build": {
        "make": "Ford", "model": "Fiesta", "fuel_type": "Petrol", "engine_size": 1.0,
        "combined_mpg": 50, "performance_co2": 110,
    },
}
SIMILAR = {"25": 9200, "50": 9600, "75": 10100}  # 8,995 is below this range, 9,400 is inside
OLDER = {"25": 5400, "50": 5800, "75": 6300}
FEWER = "fewer defects than similar cars"


class FakeSearch:
    """Answers the ad search with `listings` and the price questions with statistics.

    Records the params of every call. Call number `fail_at` fails.
    """

    def __init__(self, listings: list[dict], fail_at: int | None = None):
        self.listings, self.fail_at, self.calls = listings, fail_at, []

    def __call__(self, params: dict) -> dict:
        self.calls.append(params)
        if len(self.calls) == self.fail_at:
            raise MarketCheckError("HTTP 429: Quota exhausted")
        if "stats" not in params:
            return {"num_found": len(self.listings), "listings": self.listings}
        # The ads here are from 2018 or later, so their similar cars start in 2017.
        first_year = int(params["vehicle_registration_date_range"][:4])
        return {"stats": {"price": {"count": 34, "percentiles": SIMILAR if first_year >= 2017 else OLDER}}}


@pytest.fixture
def engine(tmp_path, monkeypatch):
    """The engine on the real config files and on small data files, all in a temporary folder."""
    shutil.copytree("config", tmp_path / "config")
    (tmp_path / "src" / "joins").mkdir(parents=True)
    shutil.copy("src/joins/ad_names.toml", tmp_path / "src" / "joins")
    monkeypatch.chdir(tmp_path)
    Path("web").mkdir()
    Path("web/index.html").write_text("<p>synthetic page</p>")
    for folder in ("layer3", "layer4"):
        Path("data/processed", folder).mkdir(parents=True)
    with duckdb.connect() as con:
        con.execute(f"""
            COPY (
                SELECT 2025 AS year, 'FIESTA' AS family, 'PE' AS fuel, 1000 AS engine_bucket, 51000 AS tests,
                    0.7::DOUBLE AS R_core, 0.65::DOUBLE AS low_core, 0.75::DOUBLE AS high_core,
                    true AS has_score_core, '{FEWER}' AS label_core
            ) TO 'data/processed/layer3/units.parquet'
        """)
        con.execute("""
            COPY (SELECT 2025 AS year, 'PE' AS fuel, 7 AS age, 40000 AS mileage_band, 0.07::DOUBLE AS p_core)
            TO 'data/processed/layer3/baseline.parquet'
        """)
        # The car of 2019 is clean. The car of 2018 has a serious defect with rust.
        con.execute("""
            COPY (
                SELECT vehicle_id, 'FIESTA' AS family, first_use_year, 41000 AS latest_miles,
                    DATE '2025-06-01' AS test_date, TIMESTAMP '2025-06-01 10:00' AS completed_date,
                    true AS passed, 41000 AS miles,
                    defects::STRUCT(kind VARCHAR, "text" VARCHAR, "group" VARCHAR)[] AS defects
                FROM (VALUES
                    (1, 2019, []),
                    (2, 2018, [{'kind': 'serious', 'text': 'Sill rusted through', 'group': 'structure'}])
                ) AS cars (vehicle_id, first_use_year, defects)
            ) TO 'data/processed/layer4/family_histories.parquet'
        """)
    engine = load_engine(Path("config/marketcheck.toml"))
    yield engine
    engine.histories.close()

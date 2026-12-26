"""Convert the DVSA MOT bulk archives to Parquet, one file per month.

Run from the repo root: .venv/bin/python -m src.ingest.mot_to_parquet
"""

import argparse
import re
import tempfile
import zipfile
from pathlib import Path

import duckdb

MEMBER_NAME = re.compile(r"dft_test_(result|item)_extract_([0-9]{6})\.csv")

# Column order is the CSV header order (docs/data-notes.md, sections 3 and 4).
COLUMNS = {
    "result": {
        "test_id": "BIGINT",
        "vehicle_id": "BIGINT",
        "test_date": "DATE",
        "test_class_id": "INTEGER",
        "test_type": "VARCHAR",
        "test_result": "VARCHAR",
        "test_mileage": "INTEGER",
        "postcode_area": "VARCHAR",
        "make": "VARCHAR",
        "model": "VARCHAR",
        "colour": "VARCHAR",
        "fuel_type": "VARCHAR",
        "cylinder_capacity": "INTEGER",
        "first_use_date": "DATE",
        "completed_date": "TIMESTAMP",
    },
    "item": {
        "test_id": "BIGINT",
        "rfr_id": "INTEGER",
        "rfr_type_code": "VARCHAR",
        "mot_test_rfr_location_type_id": "INTEGER",
        "dangerous_mark": "VARCHAR",
        "completed_date": "TIMESTAMP",
    },
}


def convert_zip(zip_path: Path, output_dir: Path, written: set[Path]) -> dict[str, int]:
    """Write one Parquet file per monthly CSV in the archive. Returns rows per member.

    `written` holds the files already written in this run. A second member for the same
    file is an error, so one month can never overwrite another.
    """
    rows = {}
    try:
        with zipfile.ZipFile(zip_path) as archive:
            for info in archive.infolist():
                match = MEMBER_NAME.fullmatch(Path(info.filename).name)
                if not match:
                    continue
                kind, month = match.groups()
                target = output_dir / f"test_{kind}" / f"{month}.parquet"
                if target in written:
                    raise ValueError(f"{zip_path}: {info.filename}: {target} already written in this run")
                rows[info.filename] = _convert_member(archive, info, target, COLUMNS[kind])
                written.add(target)
    except zipfile.BadZipFile as error:
        raise ValueError(f"{zip_path}: corrupt or incomplete zip: {error}") from error
    if not rows:
        raise ValueError(f"{zip_path}: no monthly MOT CSV files found in this zip")
    return rows


def _convert_member(
    archive: zipfile.ZipFile, info: zipfile.ZipInfo, target: Path, columns: dict[str, str]
) -> int:
    """Convert one monthly CSV. The target file appears only after its row count is verified."""
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent.parent) as tmp:
        csv_path = Path(tmp) / "month.csv"
        parquet_path = Path(tmp) / "month.parquet"
        csv_rows = _extract_csv(archive, info, csv_path, list(columns))
        try:
            parquet_rows = _write_parquet(csv_path, parquet_path, columns)
        except duckdb.Error as error:
            raise ValueError(f"{archive.filename}: {info.filename}: {error}") from error
        if parquet_rows != csv_rows:
            raise ValueError(
                f"{archive.filename}: {info.filename}: "
                f"CSV has {csv_rows} data rows, Parquet has {parquet_rows}"
            )
        parquet_path.replace(target)
    return parquet_rows


def _extract_csv(
    archive: zipfile.ZipFile, info: zipfile.ZipInfo, csv_path: Path, columns: list[str]
) -> int:
    """Stream one member to disk, check its header, and return its data-row count."""
    with archive.open(info) as source, csv_path.open("wb") as target:
        header = source.readline()
        if header.rstrip(b"\r\n") != ",".join(columns).encode():
            raise ValueError(f"{archive.filename}: {info.filename}: unexpected header {header!r}")
        target.write(header)
        rows = 0
        while chunk := source.read(1 << 20):
            target.write(chunk)
            rows += chunk.count(b"\n")
    return rows


def _write_parquet(csv_path: Path, parquet_path: Path, columns: dict[str, str]) -> int:
    """Write the CSV as typed Parquet and return the number of rows in the Parquet file."""
    # DuckDB silently rounds '12.5' to 13 when it casts to an integer. So integer
    # columns are read as text, and anything that is not a whole number is an error.
    csv_types = {
        name: "VARCHAR" if sql_type in ("BIGINT", "INTEGER") else sql_type
        for name, sql_type in columns.items()
    }
    select = ", ".join(
        f"CASE WHEN {name} IS NULL OR regexp_full_match({name}, '-?[0-9]+') "
        f"THEN {name}::{sql_type} "
        f"ELSE error('{name} is not a whole number: ' || {name}) END AS {name}"
        if sql_type in ("BIGINT", "INTEGER")
        else name
        for name, sql_type in columns.items()
    )
    with duckdb.connect() as con:
        # The explicit formats matter: the default parser drops a time zone offset silently.
        # The real files write a quote inside a quoted field as \", not as a doubled quote.
        # Limit: inside a quoted field, a backslash before any other character is dropped without
        # an error. The 2024 and 2025 files have no such case. Scan a new year's files first
        # (docs/data-notes.md, section 8).
        con.execute(
            f"""
            COPY (
                SELECT {select}
                FROM read_csv(
                    ?, auto_detect = false, header = true, columns = {csv_types},
                    delim = ',', quote = '"', escape = '\\',
                    dateformat = '%Y-%m-%d', timestampformat = '%Y-%m-%dT%H:%M:%S.%gZ'
                )
            ) TO ? (FORMAT parquet, COMPRESSION zstd)
            """,
            [str(csv_path), str(parquet_path)],
        )
        return con.execute("SELECT count(*) FROM read_parquet(?)", [str(parquet_path)]).fetchone()[0]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw-dir", type=Path, default=Path("data/raw/mot"))
    parser.add_argument("--output-dir", type=Path, default=Path("data/processed/mot"))
    args = parser.parse_args()
    zip_paths = sorted(args.raw_dir.glob("*.zip"))
    if not zip_paths:
        raise SystemExit(f"No zip files found in {args.raw_dir}")
    written: set[Path] = set()
    for zip_path in zip_paths:
        for member, rows in convert_zip(zip_path, args.output_dir, written).items():
            print(f"{member}: {rows:,} rows")


if __name__ == "__main__":
    main()

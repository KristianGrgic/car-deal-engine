"""Tests for the MOT converter.

All data here is SYNTHETIC, except the rows copied from the real DVSA files in the escaping test.
"""

import zipfile
from datetime import date, datetime
from pathlib import Path

import duckdb
import pytest

from src.ingest.mot_to_parquet import COLUMNS, convert_zip, main

RESULT_HEADER = (
    "test_id,vehicle_id,test_date,test_class_id,test_type,test_result,test_mileage,postcode_area,"
    "make,model,colour,fuel_type,cylinder_capacity,first_use_date,completed_date"
)
ITEM_HEADER = "test_id,rfr_id,rfr_type_code,mot_test_rfr_location_type_id,dangerous_mark,completed_date"
RESULT_ROW = "1,10,2025-01-16,4,NT,P,{mileage},BN,FORD,{model},RED,PE,{cc},2015-03-09,2025-01-16T12:11:50.000Z"
ITEM_ROW = "1,31322,A,25,,2025-01-01T09:59:16.000Z"


def result_row(mileage: str = "50000", model: str = "FIESTA", cc: str = "1242") -> str:
    return RESULT_ROW.format(mileage=mileage, model=model, cc=cc)


def result_member(month: str) -> str:
    return f"dft_test_result_extracts_2025/dft_test_result_extract_{month}.csv"


def build_zip(zip_path: Path, members: dict[str, list[str]]) -> None:
    """Build a synthetic stored zip from {member name: lines}."""
    zip_path.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_STORED) as archive:
        for name, lines in members.items():
            archive.writestr(name, "\n".join(lines) + "\n")


@pytest.fixture
def convert(tmp_path: Path):
    """Build a synthetic zip and convert it."""

    def run(members: dict[str, list[str]]) -> dict[str, int]:
        zip_path = tmp_path / "raw" / "synthetic.zip"
        build_zip(zip_path, members)
        return convert_zip(zip_path, tmp_path / "out", set())

    return run


def files_in(folder: Path) -> list[str]:
    return sorted(str(p.relative_to(folder)) for p in folder.rglob("*") if p.is_file())


def read(path: Path) -> list[tuple]:
    return duckdb.sql(f"SELECT * FROM read_parquet('{path}')").fetchall()


def schema(path: Path) -> dict[str, str]:
    rows = duckdb.sql(f"DESCRIBE SELECT * FROM read_parquet('{path}')").fetchall()
    return {row[0]: row[1] for row in rows}


def test_result_months_become_typed_parquet_files(convert, tmp_path):
    jan, feb = result_member("202501"), result_member("202502")
    rows = convert({jan: [RESULT_HEADER, result_row(), result_row()], feb: [RESULT_HEADER, result_row()]})

    assert rows == {jan: 2, feb: 1}
    folder = tmp_path / "out" / "test_result"
    assert files_in(tmp_path / "out") == ["test_result/202501.parquet", "test_result/202502.parquet"]
    assert len(read(folder / "202501.parquet")) == 2
    assert read(folder / "202502.parquet") == [
        (1, 10, date(2025, 1, 16), 4, "NT", "P", 50000, "BN", "FORD", "FIESTA", "RED", "PE", 1242,
         date(2015, 3, 9), datetime(2025, 1, 16, 12, 11, 50))
    ]
    assert schema(folder / "202501.parquet") == {
        "test_id": "BIGINT", "vehicle_id": "BIGINT", "test_date": "DATE", "test_class_id": "INTEGER",
        "test_type": "VARCHAR", "test_result": "VARCHAR", "test_mileage": "INTEGER",
        "postcode_area": "VARCHAR", "make": "VARCHAR", "model": "VARCHAR", "colour": "VARCHAR",
        "fuel_type": "VARCHAR", "cylinder_capacity": "INTEGER", "first_use_date": "DATE",
        "completed_date": "TIMESTAMP",
    }


def test_item_months_become_typed_parquet_files(convert, tmp_path):
    jan, feb = (f"items/dft_test_item_extract_{month}.csv" for month in ("202501", "202502"))
    rows = convert({jan: [ITEM_HEADER, ITEM_ROW, ITEM_ROW], feb: [ITEM_HEADER, ITEM_ROW]})

    assert rows == {jan: 2, feb: 1}
    folder = tmp_path / "out" / "test_item"
    assert files_in(tmp_path / "out") == ["test_item/202501.parquet", "test_item/202502.parquet"]
    assert len(read(folder / "202501.parquet")) == 2
    assert read(folder / "202502.parquet") == [(1, 31322, "A", 25, None, datetime(2025, 1, 1, 9, 59, 16))]
    assert schema(folder / "202501.parquet") == {
        "test_id": "BIGINT", "rfr_id": "INTEGER", "rfr_type_code": "VARCHAR",
        "mot_test_rfr_location_type_id": "INTEGER", "dangerous_mark": "VARCHAR",
        "completed_date": "TIMESTAMP",
    }


def test_blank_numbers_become_null_and_zero_stays_zero(convert, tmp_path):
    convert({result_member("202501"): [RESULT_HEADER, result_row(mileage="", cc=""), result_row(mileage="0")]})

    path = tmp_path / "out" / "test_result" / "202501.parquet"
    values = duckdb.sql(f"SELECT test_mileage, cylinder_capacity FROM read_parquet('{path}')").fetchall()
    assert values == [(None, None), (0, 1242)]


def test_quoted_comma_in_model_survives(convert, tmp_path):
    convert({result_member("202501"): [RESULT_HEADER, result_row(model='"C-MAX, GRAND"')]})

    row = read(tmp_path / "out" / "test_result" / "202501.parquet")[0]
    assert row[list(COLUMNS["result"]).index("model")] == "C-MAX, GRAND"


def test_wrong_header_raises_and_leaves_no_file(convert, tmp_path):
    swapped = RESULT_HEADER.replace("make,model", "model,make")
    with pytest.raises(ValueError, match="dft_test_result_extract_202501.csv: unexpected header"):
        convert({result_member("202501"): [swapped, result_row()]})
    assert files_in(tmp_path / "out") == []


@pytest.mark.parametrize("mileage", ["abc", "12.5", "99999999999"])
def test_uncastable_value_raises_and_leaves_no_file(convert, tmp_path, mileage):
    with pytest.raises(ValueError, match="dft_test_result_extract_202501.csv"):
        convert({result_member("202501"): [RESULT_HEADER, result_row(mileage=mileage)]})
    assert files_in(tmp_path / "out") == []


def test_row_count_mismatch_raises_and_leaves_no_file(convert, tmp_path):
    # A line break inside a quoted field: two lines in the CSV, one row in DuckDB.
    with pytest.raises(ValueError, match="CSV has 2 data rows, Parquet has 1"):
        convert({result_member("202501"): [RESULT_HEADER, result_row(model='"A\nB"')]})
    assert files_in(tmp_path / "out") == []


def test_unexpected_and_traversal_members_are_not_written(convert, tmp_path):
    good = "../../dft_test_result_extract_202501.csv"
    rows = convert({
        "../x.csv": ["evil"],
        "folder/readme.txt": ["evil"],
        "../../dft_test_result_extract_202501.csv.exe": ["evil"],
        good: [RESULT_HEADER, result_row()],
    })
    assert rows == {good: 1}
    assert files_in(tmp_path) == ["out/test_result/202501.parquet", "raw/synthetic.zip"]
    assert not (tmp_path.parent / "x.csv").exists()
    assert not (tmp_path.parent / "dft_test_result_extract_202501.csv").exists()


@pytest.fixture
def run_main(tmp_path: Path, monkeypatch):
    """Run the command line entry point on tmp_path/raw."""

    def run() -> None:
        args = ["--raw-dir", str(tmp_path / "raw"), "--output-dir", str(tmp_path / "out")]
        monkeypatch.setattr("sys.argv", ["mot_to_parquet", *args])
        main()

    return run


def test_main_without_zips_exits_with_message(run_main, tmp_path):
    (tmp_path / "raw").mkdir()
    with pytest.raises(SystemExit, match="No zip files found in .*raw"):
        run_main()


def test_zip_without_monthly_files_raises(convert):
    with pytest.raises(ValueError, match="synthetic.zip: no monthly MOT CSV files"):
        convert({"folder/readme.txt": ["hello"]})


@pytest.mark.parametrize("damage", ["truncated", "bad checksum"])
def test_corrupt_zip_raises_with_its_name(tmp_path, damage):
    zip_path = tmp_path / "raw" / "broken.zip"
    build_zip(zip_path, {result_member("202501"): [RESULT_HEADER, result_row()]})
    data = zip_path.read_bytes()
    zip_path.write_bytes(data[:200] if damage == "truncated" else data.replace(b"FIESTA", b"FIESTB"))
    with pytest.raises(ValueError, match="broken.zip: corrupt or incomplete zip"):
        convert_zip(zip_path, tmp_path / "out", set())
    assert files_in(tmp_path / "out") == []


def test_same_month_twice_in_one_zip_raises(convert, tmp_path):
    name = "dft_test_result_extract_202501.csv"
    with pytest.raises(ValueError, match="already written in this run"):
        convert({
            f"a/{name}": [RESULT_HEADER, result_row(mileage="1")],
            f"b/{name}": [RESULT_HEADER, result_row(mileage="2")],
        })
    assert read(tmp_path / "out" / "test_result" / "202501.parquet")[0][6] == 1


def test_same_month_in_two_zips_raises_but_a_rerun_does_not(run_main, tmp_path):
    members = {result_member("202501"): [RESULT_HEADER, result_row()]}
    build_zip(tmp_path / "raw" / "a.zip", members)
    run_main()
    run_main()
    build_zip(tmp_path / "raw" / "b.zip", members)
    with pytest.raises(ValueError, match="b.zip: .*already written in this run"):
        run_main()


def test_timestamp_with_offset_raises(convert, tmp_path):
    row = result_row().replace("50.000Z", "50.000+01:00")
    with pytest.raises(ValueError, match="dft_test_result_extract_202501.csv"):
        convert({result_member("202501"): [RESULT_HEADER, row]})
    assert files_in(tmp_path / "out") == []


# The first five rows are copied from the real DVSA files (public open data). They show the real
# escaping: \" inside a quoted field, and a plain backslash in an unquoted field.
# The IVECO row has the real make value in an otherwise synthetic row.
REAL_ESCAPING_ROWS = r'''
809943805,988777380,2024-01-22,4,NT,F,44741,CH,LAND ROVER,"SERIES 3 109\"",WHITE,PE,3528,1983-07-19,2024-01-22T17:03:19.000Z
166493707,266925283,2024-01-29,1,NT,F,9445,GL,PEUGEOT,"STREETZONE 50 2T 12\"",GREEN,PE,49,2020-12-11,2024-01-29T16:34:24.000Z
1205718171,471105022,2024-03-09,4,NT,P,132267,EH,MERCEDES-BENZ,MOTORHOME\CAMPER,WHITE,DI,2148,2008-08-07,2024-03-09T11:24:30.000Z
722848225,1196514815,2024-07-04,4,NT,P,84296,NG,CITROEN,CAMPERVAN\ MOTORHOME,WHITE,DI,2200,2021-06-27,2024-07-04T10:09:33.000Z
1572391671,106083562,2024-07-12,2,NT,P,0,WD,S\S,SS,MULTI-COLOUR,PE,1605,1998-08-19,2024-07-12T09:19:20.000Z
1,10,2024-01-16,4,NT,P,50000,BN,"IVECO ,MOTORHOME",DAILY,WHITE,DI,2998,2015-03-09,2024-01-16T12:11:50.000Z
'''.strip().splitlines()


def test_real_quote_and_backslash_escaping(convert, tmp_path):
    convert({result_member("202401"): [RESULT_HEADER, *REAL_ESCAPING_ROWS]})

    path = tmp_path / "out" / "test_result" / "202401.parquet"
    assert duckdb.sql(f"SELECT make, model FROM read_parquet('{path}')").fetchall() == [
        ("LAND ROVER", 'SERIES 3 109"'),
        ("PEUGEOT", 'STREETZONE 50 2T 12"'),
        ("MERCEDES-BENZ", "MOTORHOME\\CAMPER"),
        ("CITROEN", "CAMPERVAN\\ MOTORHOME"),
        ("S\\S", "SS"),
        ("IVECO ,MOTORHOME", "DAILY"),
    ]

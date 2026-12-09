import json
import logging
import pathlib
import sys

import pyarrow as pa
import pyarrow.parquet as pq

logger = logging.getLogger(__name__)

REPO_ROOT = pathlib.Path(__file__).parents[2]
DATA_FIXTURES = REPO_ROOT / "data" / "fixtures"

ROWS = [
    {"row_id": 0, "label": "zero", "value": 0},
    {"row_id": 1, "label": "small", "value": 42},
    {"row_id": 2, "label": "negative", "value": -7},
    {"row_id": 3, "label": "above_2_53", "value": 9007199254740993},
    {"row_id": 4, "label": "int64_max", "value": 9223372036854775807},
]
SCHEMA = pa.schema(
    [
        ("row_id", pa.int64()),
        ("label", pa.string()),
        ("value", pa.int64()),
    ]
)


def _write_parquet(table: pa.Table, dir: pathlib.Path) -> None:
    dir.mkdir(parents=True, exist_ok=True)
    with open(dir / "report.parquet", "wb") as f:
        pq.write_table(table, f, compression="snappy")


def _write_json(dir: pathlib.Path) -> None:
    dir.mkdir(parents=True, exist_ok=True)
    report = {
        "columns": SCHEMA.names,
        "rows": [[str(v) for v in row.values()] for row in ROWS],
    }
    with open(dir / "report.expected.json", "w") as f:
        json.dump(report, f, indent=4)


def write_report_fixture() -> int:
    try:
        table = pa.Table.from_pylist(ROWS, SCHEMA)
        _write_parquet(table, DATA_FIXTURES)
        _write_json(DATA_FIXTURES)
        logger.info("Report fixture written successfully")
        return 0
    except Exception as e:
        logger.error("Error writing report fixture: %s", e)
        return 1


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    sys.exit(write_report_fixture())

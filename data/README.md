# data/

Local data lives here and is **ignored by git**: only this file is versioned. Nothing downloaded, generated or exported is committed, which avoids size and licensing questions and keeps real data out of history.

Each source's URL, terms, retrieval date and checksum are recorded in its manifest and in the findings of phase 00, not by committing the files.

## `data/fixtures/`

Synthetic files that code writes for the build, today the report snapshot:

- `report.parquet`: five synthetic rows for the report shell.
- `report.expected.json`: the same rows as strings, which `tools/stack/check_report.py` compares with the exported page.

`make report-build` regenerates both from [`tools/stack/write_report_fixture.py`](../tools/stack/write_report_fixture.py) on every run, and creates the folder on a fresh clone. They are never committed and never edited by hand: change the rows in the script.

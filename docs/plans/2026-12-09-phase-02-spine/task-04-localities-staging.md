# Task 04: Localities staging

- **Phase:** [02, spine](README.md)
- **Status:** todo
- **Depends on:** task 03
- **Commit:** `feat(pipelines): stage the IBGE municipality list`

Spec item 3, for the list. Typed Parquet, validated by a contract, with the state derived without depending on fields that can be null.

## Files

- Create: `apps/pipelines/src/mercury/spine/__init__.py`, `spine/localities.py`, `spine/staging.py`
- Create: `apps/pipelines/tests/fixtures/ibge.py` (the list builder only; the mesh builder comes in task 5), `tests/unit/test_localities.py`, `tests/integration/test_staging.py`

## Produces

```python
# spine/localities.py
LOCALITIES_SCHEMA: pa.Schema
# municipality_code int32, name string,
# state_code int16, state_abbreviation string, state_name string,
# region_code int16, region_abbreviation string, region_name string,
# immediate_region_code int32 (nullable), immediate_region_name string (nullable),
# intermediate_region_code int32 (nullable), intermediate_region_name string (nullable)

@dataclass(frozen=True)
class Violation:
    municipality_code: int | None
    rule: str                 # "code_has_seven_digits" | "code_unique" | "name_not_empty"
                              # | "state_present" | "region_present" | "state_matches_prefix"
    detail: str

def parse_localities(raw: bytes) -> pa.Table: ...
def localities_violations(table: pa.Table) -> list[Violation]: ...

# spine/staging.py
def staging_key(source: str, vintage: str, raw_sha256: str) -> str: ...
    # "staging/ibge/<source without 'ibge_'>/<vintage>/<raw_sha256[:12]>.parquet"
def write_parquet(s3, bucket: str, key: str, table: pa.Table) -> None: ...
def read_parquet(s3, bucket: str, key: str) -> pa.Table: ...

# tests/fixtures/ibge.py
def municipality(code: int, name: str, *, state: tuple[int, str, str] = ..., region: tuple[int, str, str] = ...,
                 micro: bool = True, immediate: bool = True) -> dict: ...
def localities_json(rows: list[dict]) -> bytes: ...
```

## Steps

- [ ] Write the unit tests; run them and see them fail.
- [ ] Implement `parse_localities`:
  - `state_code = int(str(id)[:2])`.
  - The state's and region's attributes are read from `regiao-imediata.regiao-intermediaria.UF`, or from `microrregiao.mesorregiao.UF` when that path is null.
  - When both paths are null, the attributes stay null, and the contract reports the code.
  - Keep `UF.id` as `record_state_code`, a column used only by the contract, so `state_matches_prefix` compares the two. Drop it before writing.
- [ ] Implement `localities_violations`. It returns every violation, not only the first.
- [ ] Implement the `staging.py` helpers. Use their own code; do not import `mercury.skeleton.parquet`, which leaves in phase 05.
- [ ] Run all tests and see them pass.

## Tests

Unit (`test_localities.py`):

- [ ] `test_parses_three_municipalities_into_schema`: the schema equals `LOCALITIES_SCHEMA`, and there are 3 rows.
- [ ] `test_state_from_prefix_when_microrregiao_is_null`: the 5101837 shape, with `micro=False`, gives state 51, `MT`, region 5, `CO`.
- [ ] `test_state_from_microrregiao_when_regiao_imediata_is_null`: state attributes present; the immediate and intermediate region columns are null.
- [ ] `test_both_paths_null_is_a_violation`: the rule is `state_present`, with the code.
- [ ] `test_prefix_disagrees_with_record_state`: code 3550308 with UF 33 gives the rule `state_matches_prefix`.
- [ ] `test_six_digit_code_is_a_violation`, `test_duplicate_code_is_a_violation`, `test_blank_name_is_a_violation` (whitespace only counts as blank).
- [ ] `test_accented_names_unchanged`: `"Ribeirãozinho do Maranhão"` and `"São Paulo"` read back byte for byte.
- [ ] `test_valid_list_has_no_violations`.

Integration (`test_staging.py`):

- [ ] `test_parquet_round_trip_keeps_schema_and_rows`: write, then read from the test bucket; the tables are equal.

## Verify

```bash
make lint typecheck test
```

To prove the prefix rule is real: change the rule to compare with the record's own state, see `test_prefix_disagrees_with_record_state` fail, and restore it.

## Evidence

## As built

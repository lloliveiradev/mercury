# Task 02: Source manifests

- **Phase:** [02, spine](README.md)
- **Status:** done
- **Depends on:** task 00 (the terms)
- **Commit:** `feat(pipelines): add the IBGE source manifests`

Spec item 1. One manifest per source, versioned in git, in a format that PRF and INMET reuse in phases 03 and 04.

## Files

- Create: `apps/pipelines/src/mercury/sources/__init__.py`, `sources/manifest.py`, `sources/manifests/ibge_localities.toml`, `sources/manifests/ibge_municipal_mesh.toml`
- Create: `apps/pipelines/tests/unit/test_manifest.py`

## Produces

```python
@dataclass(frozen=True)
class SourceFile:
    name: str  # file name as received, e.g. "BR_Municipios_2025.zip"
    url: str
    content_type: str  # expected Content-Type, e.g. "application/zip"


@dataclass(frozen=True)
class Retrieval:
    retrieved_on: date
    file: str
    sha256: str  # 64 lowercase hex characters
    size_bytes: int


@dataclass(frozen=True)
class SourceManifest:
    source: str  # "ibge_localities" | "ibge_municipal_mesh"; equals the file stem
    publisher: str
    vintage: str  # "current" for the list, "2025" for the mesh
    files: tuple[SourceFile, ...]
    terms_url: str
    terms_summary: str
    terms_checked_on: date
    retrievals: tuple[Retrieval, ...]
    extra: Mapping[str, Any]  # source-specific keys: crs, encoding, operational_areas


class ManifestError(Exception): ...


def load_manifest(source: str) -> SourceManifest: ...
def parse_manifest(text: str, source: str) -> SourceManifest: ...
```

The mesh manifest's `extra` holds `crs = "EPSG:4674"`, `encoding = "UTF-8"`, `layer = "BR_Municipios_2025"` and `operational_areas = [4300001, 4300002]`. Task 5 may add `crs_as_read` (README, decision 17).

## Steps

- [x] Write the tests below; run them and see them fail.
- [x] Implement `parse_manifest` with `tomllib.loads`, and `load_manifest` with `importlib.resources.files("mercury.sources.manifests")`.
- [x] Write both TOML files with the URLs, the terms from task 0, and an empty `retrievals = []`. The URLs:
  - `https://servicodados.ibge.gov.br/api/v1/localidades/municipios`
  - `https://geoftp.ibge.gov.br/organizacao_do_territorio/malhas_territoriais/malhas_municipais/municipio_2025/Brasil/BR_Municipios_2025.zip`
- [x] Run the tests and see them pass.

## Tests

- [x] `test_loads_both_ibge_manifests`: both load, and `source` equals the file stem.
- [x] `test_missing_required_key_names_it`: a TOML without `terms_url` raises `ManifestError`, and the message contains `terms_url`.
- [x] `test_retrieval_checksum_must_be_hex64`: `sha256 = "abc"` raises `ManifestError`.
- [x] `test_source_must_match_file_stem`: `source = "x"` in a file loaded as `ibge_localities` raises.
- [x] `test_mesh_manifest_declares_crs_encoding_and_operational_areas`: `extra["crs"] == "EPSG:4674"`, `extra["encoding"] == "UTF-8"`, `extra["operational_areas"] == [4300001, 4300002]`.
- [x] `test_no_url_literal_outside_manifests`: no file under `src/mercury` except the manifests contains `ibge.gov.br`. A grep in a test keeps the rule enforced.

## Verify

```bash
make lint typecheck test-unit
```

Once the image is rebuilt (task 7), check that the TOML files ship in it:

```bash
docker compose --env-file .env -f infra/docker/compose.yaml exec dagster-code \
  python -c "from mercury.sources.manifest import load_manifest; print(load_manifest('ibge_municipal_mesh').vintage)"
```

The command prints `2025`.

## Evidence

Local runs on macOS with Python 3.13, finished at 2026-12-16 02:34 UTC (2026-12-15 in BRT).

- `make lint typecheck test-unit`: ruff passes with 100 files formatted, pyright reports 0 errors, and pytest reports 33 passed and 25 deselected (integration).
- The URL rule was broken on purpose: a temporary module under `src/mercury` with `https://geoftp.ibge.gov.br/x` made `test_no_url_literal_outside_manifests` fail. The module was removed.
- `load_manifest` returns `vintage == "2025"` for the mesh, and `datetime.date(2026, 12, 15)` as `terms_checked_on` for both manifests.
- `uv build --wheel` puts both TOML files under `mercury/sources/manifests/` in the wheel.
- Not run: the check inside the `dagster-code` image, which waits for the rebuild in task 7. CI has not run on these files.

## Review follow-ups

Found while reviewing the task against this file, and fixed:

1. `test_no_url_literal_outside_manifests` could not fail. It passed the quotes to `grep` as part of the pattern, its `--exclude-dir` matched nothing, and it only ran from the repository root. It now reads the files of the package with `pathlib`.
2. The localities `content_type` carried `; charset=utf-8`, but task 3 compares only what comes before the `;`. It is now `application/json`.
3. The checksum pattern accepted uppercase letters. It now accepts lowercase only, as `hexdigest()` writes it.
4. A missing key in `files` or `retrievals`, or a missing `source` or `files`, raised `KeyError`. An invalid date raised `TypeError` or `ValueError`. All of these now raise `ManifestError`.
5. A fix for item 4 left `terms_checked_on` as a `str` on the loaded manifest, and no test noticed. `test_dates_load_from_a_string_or_a_toml_date` now covers both dates.

## As built

What differs from the text above, with the reason:

- Neither manifest has `retrievals = []`, and the key is optional. TOML does not let a later `[[retrievals]]` table extend an array written that way, so the append of task 8 (README, decision 2) would not have parsed. An absent key loads as `()`. `test_retrieval_can_be_appended_to_a_manifest` covers it.
- Both dates accept a quoted ISO 8601 string or a TOML date, because retrievals are written by hand.
- `test_no_url_literal_outside_manifests` uses `pathlib`, not `grep` (follow-up 1).
- Tests added beyond the list: `test_retrieval_date_must_be_iso8601`, `test_dates_load_from_a_string_or_a_toml_date` and `test_retrieval_can_be_appended_to_a_manifest`. `test_missing_required_key_names_it` also covers keys missing inside `files` and `retrievals`.
- The mesh `terms_url` is `liv102268.pdf`. Task 0 mentions `liv102169.pdf`, which came from a web search. The owner searched the IBGE library, found no such file, and tested the URL in the manifest (2026-12-15).
- Known limit: apart from the dates, value types are not validated. For example, a numeric `sha256` raises `TypeError`, and a quoted `size_bytes` loads as a `str`. The manifests are versioned and loaded by the tests, so this was left out.

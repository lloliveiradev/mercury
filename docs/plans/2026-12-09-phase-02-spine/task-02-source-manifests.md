# Task 02: Source manifests

- **Phase:** [02, spine](README.md)
- **Status:** todo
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
    name: str                 # file name as received, e.g. "BR_Municipios_2025.zip"
    url: str
    content_type: str         # expected Content-Type, e.g. "application/zip"

@dataclass(frozen=True)
class Retrieval:
    retrieved_on: date
    file: str
    sha256: str               # 64 lowercase hex characters
    size_bytes: int

@dataclass(frozen=True)
class SourceManifest:
    source: str               # "ibge_localities" | "ibge_municipal_mesh"; equals the file stem
    publisher: str
    vintage: str              # "current" for the list, "2025" for the mesh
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

- [ ] Write the tests below; run them and see them fail.
- [ ] Implement `parse_manifest` with `tomllib.loads`, and `load_manifest` with `importlib.resources.files("mercury.sources.manifests")`.
- [ ] Write both TOML files with the URLs, the terms from task 0, and an empty `retrievals = []`. The URLs:
  - `https://servicodados.ibge.gov.br/api/v1/localidades/municipios`
  - `https://geoftp.ibge.gov.br/organizacao_do_territorio/malhas_territoriais/malhas_municipais/municipio_2025/Brasil/BR_Municipios_2025.zip`
- [ ] Run the tests and see them pass.

## Tests

- [ ] `test_loads_both_ibge_manifests`: both load, and `source` equals the file stem.
- [ ] `test_missing_required_key_names_it`: a TOML without `terms_url` raises `ManifestError`, and the message contains `terms_url`.
- [ ] `test_retrieval_checksum_must_be_hex64`: `sha256 = "abc"` raises `ManifestError`.
- [ ] `test_source_must_match_file_stem`: `source = "x"` in a file loaded as `ibge_localities` raises.
- [ ] `test_mesh_manifest_declares_crs_encoding_and_operational_areas`: `extra["crs"] == "EPSG:4674"`, `extra["encoding"] == "UTF-8"`, `extra["operational_areas"] == [4300001, 4300002]`.
- [ ] `test_no_url_literal_outside_manifests`: no file under `src/mercury` except the manifests contains `ibge.gov.br`. A grep in a test keeps the rule enforced.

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

## As built

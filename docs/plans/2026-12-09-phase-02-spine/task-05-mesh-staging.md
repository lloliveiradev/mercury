# Task 05: Mesh staging

- **Phase:** [02, spine](README.md)
- **Status:** todo
- **Depends on:** tasks 00 (ADR-0013) and 04
- **Commit:** `feat(pipelines): stage the 2025 municipal mesh`

Spec item 3, for the mesh. The shapefile is read with its reference system checked, the operational areas are marked, and the codes are reconciled with the list.

## Files

- Modify: `apps/pipelines/pyproject.toml` (add `pyogrio==0.13.0`), `uv.lock`
- Create: `apps/pipelines/src/mercury/spine/mesh.py`, `tests/unit/test_mesh.py`
- Modify: `apps/pipelines/tests/fixtures/ibge.py` (mesh builder and WKB helpers), `sources/manifests/ibge_municipal_mesh.toml` (`crs_as_read`, if needed)

## Produces

```python
# spine/mesh.py
MESH_SCHEMA: pa.Schema
# municipality_code int32, name string, state_code int16,
# immediate_region_code int32, intermediate_region_code int32,
# area_km2 float64, is_operational_area bool, geometry binary (WKB)
# schema metadata: {b"mercury.crs": b"EPSG:4674"}


class MeshError(Exception): ...  # wrong CRS, wrong layer, missing field


def read_mesh(zip_path: Path, manifest: SourceManifest) -> pa.Table: ...


@dataclass(frozen=True)
class CodeReport:
    only_in_list: list[int]
    only_in_mesh: list[int]  # excluding the declared operational areas
    operational_areas: list[int]
    name_differences: list[tuple[int, str, str]]  # (code, list name, mesh name)

    @property
    def codes_match(self) -> bool: ...  # both lists empty


def mesh_code_report(localities: pa.Table, mesh: pa.Table) -> CodeReport: ...


# tests/fixtures/ibge.py
def polygon_wkb(
    *rings: Sequence[tuple[float, float]],
) -> bytes: ...  # little-endian WKB Polygon
def multipolygon_wkb(*polygons: Sequence[Sequence[tuple[float, float]]]) -> bytes: ...
def mesh_zip(
    dest: Path,
    features: list[dict],
    *,
    crs: str = "EPSG:4674",
    layer: str = "BR_Municipios_2025",
    encoding: str = "UTF-8",
) -> Path:
    ...
    # writes a shapefile with pyogrio.write_arrow into a temporary folder, then zips .shp .shx .dbf .prj .cpg
```

## Steps

- [ ] Add `pyogrio==0.13.0` with `uv add --package pipelines`. Run `uv lock` and `make bootstrap`, and check that the image builds on `arm64` here and that the CI build on `amd64` passes.
- [ ] Record on the real zip, on the host: what `pyogrio.read_info` reports as `crs`, and whether it equals `EPSG:4674`. If it does not, write `crs_as_read` into the manifest (README, decision 17), and record why in "As built".
- [ ] Write the unit tests; run them and see them fail.
- [ ] Implement `read_mesh`:
  - Read with `pyogrio.read_arrow(f"/vsizip/{zip_path}/{layer}.shp", encoding=manifest encoding)`.
  - Compare the reported CRS with the manifest. If they differ, raise `MeshError` with both values.
  - Rename the fields to the schema, and convert the codes from text to integers.
  - Set `is_operational_area` from the manifest's `operational_areas`.
  - Pass the geometry through as WKB.
- [ ] Implement `mesh_code_report`. The name differences compare the list's name with the mesh's `NM_MUN`, exactly, after Unicode NFC normalization of both.
- [ ] Measure `read_mesh` on the real zip on the host: the time and the peak RSS (`/usr/bin/time -l`). Record both in Evidence.
- [ ] Run all tests and see them pass.

## Tests

Unit (`test_mesh.py`, synthetic shapefiles written by `mesh_zip` into `tmp_path`):

- [ ] `test_reads_features_into_schema`: 3 features give 3 rows; the codes are `int32`; the CRS metadata is set.
- [ ] `test_rejects_other_crs`: a mesh written with `EPSG:4326` raises `MeshError`, naming both CRS.
- [ ] `test_marks_operational_areas`: 4300001 gets `is_operational_area=True`; the others get `False`.
- [ ] `test_reads_utf8_names`: `"Ribeirãozinho do Maranhão"` reads back unchanged.
- [ ] `test_mixed_polygon_and_multipolygon_are_read`: both kinds survive as WKB (the conversion to multipolygon is task 6).
- [ ] `test_code_report_matches_when_only_operational_areas_differ`: `codes_match` is true, and `operational_areas == [4300001]`.
- [ ] `test_code_report_lists_code_missing_from_list` and `test_code_report_lists_code_missing_from_mesh`.
- [ ] `test_code_report_lists_name_difference`: `(2104552, "Ribeirãozinho do Maranhão", "Governador Edison Lobão")`.
- [ ] `test_missing_field_raises`: a mesh without `CD_MUN` raises `MeshError`, naming the field.

## Verify

```bash
make lint typecheck test
```

Evidence on the real file: the CRS as reported, the feature count of 5,573, the operational areas `[4300001, 4300002]`, `codes_match` true, the name differences, the time and the peak memory.

## Evidence

## As built

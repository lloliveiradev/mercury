# Task 00: Terms, facts and the reader ADR

- **Phase:** [02, spine](README.md)
- **Status:** done
- **Depends on:** none
- **Commit:** `docs(adr): choose pyogrio to read the municipal mesh`

The spec blocks on the terms: a condition that forbids this use stops the phase. This task reads them before any product code downloads anything, checks again every fact the plan pins, and records the one new dependency.

## Files

- Create: `docs/adr/0013-pyogrio-shapefile-reader.md`
- Modify: `docs/adr/README.md` (index), `docs/specs/phase-02-spine.md` (Facts checked: the terms row, and any count that changed)

## Produces

- The conditions of use of both sources, quoted with their URL and date, ready to be copied into the manifests (task 2).
- ADR-0013, accepted: `pyogrio==0.13.0` in `apps/pipelines`, and the GDAL version it bundles.

## Steps

- [x] Read the Nota Metodológica of the Malha Municipal 2025, "Informações técnicas e legais para a utilização dos dados publicados". IBGE's hosts answered HTTP 403 to automated fetches on 2026-12-09, so read it in a browser.
  - A web search on 2026-12-09 pointed to `https://biblioteca.ibge.gov.br/visualizacao/livros/liv102169.pdf`, labelled "Notas metodológicas 01/2025", but its running header reportedly says 2024. Confirm the edition before quoting it.
  - The mesh's `LEIA-ME.txt` names the source: the "Publicações" section of `https://www.ibge.gov.br/geociencias/organizacao-do-territorio/malhas-territoriais.html`.
- [x] Record what it says about redistribution, derived works, commercial use, the required citation, and the legal value of the boundaries. Do the same for the localities API terms, if `servicodados.ibge.gov.br` publishes any. If it publishes none, say so and cite what covers it (for example the open data law IBGE invokes).
- [x] **Stop here** if a condition forbids storing the files, deriving dimensions, or publishing derived findings. Write the condition into the spec and raise it with the owner.
- [x] Check every row of the spec's [Facts checked](../../specs/phase-02-spine.md#facts-checked) again, and update any that changed. On 2026-12-09 at 21:30 BRT:
  - The API returned 5,571 municipalities: 1 with `microrregiao: null`, 0 with `regiao-imediata: null`, 27 state prefixes, and the same SHA-256 as five hours earlier.
  - The zip returned `Content-Length: 237062431` and `Last-Modified: Thu, 26 Feb 2026 20:02:48 GMT`.
- [x] In a scratch environment, not in the repository, install `pyogrio==0.13.0` and read the real zip:
  - `pyogrio.read_info("/vsizip/<zip>/BR_Municipios_2025.shp")`: record the CRS as reported, the encoding, the geometry type and the feature count.
  - `pyogrio.read_arrow(...)`: record the peak memory and the time.
  - `pyogrio.__gdal_version_string__`.
  - Then do the same inside `python:3.13.18-slim-trixie` on `linux/amd64`, since CI is `amd64`.
- [x] Write ADR-0013 in the format of the existing ADRs:
  - **Context:** the 2025 mesh is a shapefile; the boundaries API v3 serves 2022, and v4 serves a simplified 2025 without a vintage parameter.
  - **Decision:** `pyogrio`, reading to Arrow, with the geometry work in PostGIS.
  - **Alternatives:** the v4 boundaries API, `pyshp` (pure Python, but no Arrow, and WKB would have to be built by hand), `geopandas` with `shapely` (heavier, and a second geometry engine), `fiona`, and GDAL's `ogr2ogr` into PostGIS (no typed staging in between).
  - **Consequences:** a bundled GDAL in the wheel, `numpy` pulled in, and the image grows.
  - **Revisit triggers.**
- [x] Add ADR-0013 to `docs/adr/README.md`.

## Verify

```bash
make docs-check
make scan-secrets
```

The ADR quotes the measured memory and time, and the CRS string as `pyogrio` reported it.

## Evidence

- The owner downloaded the note (`nota_metodologica.pdf`, 49 pages, "Notas metodológicas 01/2026", for the 2025 mesh) and the unzipped mesh under `data/raw/brazil/IBGE/2025/meshes/`. The edition is 2026, not the 2024 the web search suggested.
- Terms of the mesh (page 9 of the note): IBGE publishes the mesh and all products derived from it "sob licença compatível com Creative Commons BY 4.0", which permits distributing, remixing, adapting and building on it, commercial use included, with credit to the original. Page 8: the mesh may be used for purposes other than statistics, within the limits the note lists, and IBGE takes no responsibility for such use. Pages 6 and 7: the boundaries are approximate and are not an official delimitation. No condition forbids storing the files, deriving dimensions or publishing derived findings, so the phase goes on.
- Facts re-checked on 2026-12-15: see the spec's [Facts checked](../../specs/phase-02-spine.md#facts-checked).
- `pyogrio` 0.13.0 on the real files: see ADR-0013. CRS `EPSG:4674`, 5,573 features, 735 MiB peak, 2.2 s on the host.
- The measurement used the unzipped files, not `/vsizip/`. The zip path is exercised in task 5 with the real zip.

## As built

- The localities API documentation page (read in a browser on 2026-12-15) has no terms of use and no licence. The manifest of the municipality list says so, and cites the page. It does not cite a law that no page states.
- The boundaries API v4 documentation does not state terms either. Its release notes say the meshes carry the 2025 revision since 2026-04-27. It was weighed and rejected in ADR-0013.

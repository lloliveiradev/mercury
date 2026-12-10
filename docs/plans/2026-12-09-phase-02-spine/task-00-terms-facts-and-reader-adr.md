# Task 00: Terms, facts and the reader ADR

- **Phase:** [02, spine](README.md)
- **Status:** todo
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

- [ ] Read the Nota Metodológica of the Malha Municipal 2025, "Informações técnicas e legais para a utilização dos dados publicados". IBGE's hosts answered HTTP 403 to automated fetches on 2026-12-09, so read it in a browser.
  - A web search on 2026-12-09 pointed to `https://biblioteca.ibge.gov.br/visualizacao/livros/liv102169.pdf`, labelled "Notas metodológicas 01/2025", but its running header reportedly says 2024. Confirm the edition before quoting it.
  - The mesh's `LEIA-ME.txt` names the source: the "Publicações" section of `https://www.ibge.gov.br/geociencias/organizacao-do-territorio/malhas-territoriais.html`.
- [ ] Record what it says about redistribution, derived works, commercial use, the required citation, and the legal value of the boundaries. Do the same for the localities API terms, if `servicodados.ibge.gov.br` publishes any. If it publishes none, say so and cite what covers it (for example the open data law IBGE invokes).
- [ ] **Stop here** if a condition forbids storing the files, deriving dimensions, or publishing derived findings. Write the condition into the spec and raise it with the owner.
- [ ] Check every row of the spec's [Facts checked](../../specs/phase-02-spine.md#facts-checked) again, and update any that changed. On 2026-12-09 at 21:30 BRT:
  - The API returned 5,571 municipalities: 1 with `microrregiao: null`, 0 with `regiao-imediata: null`, 27 state prefixes, and the same SHA-256 as five hours earlier.
  - The zip returned `Content-Length: 237062431` and `Last-Modified: Thu, 26 Feb 2026 20:02:48 GMT`.
- [ ] In a scratch environment, not in the repository, install `pyogrio==0.13.0` and read the real zip:
  - `pyogrio.read_info("/vsizip/<zip>/BR_Municipios_2025.shp")`: record the CRS as reported, the encoding, the geometry type and the feature count.
  - `pyogrio.read_arrow(...)`: record the peak memory and the time.
  - `pyogrio.__gdal_version_string__`.
  - Then do the same inside `python:3.13.18-slim-trixie` on `linux/amd64`, since CI is `amd64`.
- [ ] Write ADR-0013 in the format of the existing ADRs:
  - **Context:** the boundaries API serves only the 2022 mesh; the 2025 mesh is a shapefile.
  - **Decision:** `pyogrio`, reading to Arrow, with the geometry work in PostGIS.
  - **Alternatives:** `pyshp` (pure Python, but no Arrow, and WKB would have to be built by hand), `geopandas` with `shapely` (heavier, and a second geometry engine), `fiona`, and GDAL's `ogr2ogr` into PostGIS (no typed staging in between).
  - **Consequences:** a bundled GDAL in the wheel, `numpy` pulled in, and the image grows.
  - **Revisit triggers.**
- [ ] Add ADR-0013 to `docs/adr/README.md`.

## Verify

```bash
make docs-check
make scan-secrets
```

The ADR quotes the measured memory and time, and the CRS string as `pyogrio` reported it.

## Evidence

## As built

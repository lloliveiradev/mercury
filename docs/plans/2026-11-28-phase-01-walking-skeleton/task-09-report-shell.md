# Task 09: Report shell

- **Phase:** [01, walking skeleton](README.md)
- **Status:** done
- **Commit:** `feat(web): export a static report shell` (squashed into pull request #3)

## Files

create `apps/web/` (from `create-fumadocs-app`, Next.js, static), `apps/web/src/lib/snapshot.ts`, `apps/web/src/components/synthetic-table.tsx`, one MDX page `content/docs/synthetic.mdx` (the scaffold's content folder), `tools/stack/write_report_fixture.py`, `tools/stack/check_report.py`; modify `pnpm-workspace.yaml`, `Makefile`, `ci.yml`, and `.gitignore` and `.prettierignore` only for what the build generates (`.next/`, `out/` and `node_modules/` are already listed; add the rest after the first build, from `git status`).

## Produces

- `type SyntheticRow = { rowId: string; label: string; value: string }` and `readSnapshot(src: string): Promise<SyntheticRow[]>`, with every integer returned as a string.
- `SyntheticTable`, an async server component with the prop `src: string` (the path handed to `readSnapshot`). The MDX page renders `<SyntheticTable src="../../data/fixtures/report.parquet" />`. The component is registered for MDX in the scaffold's `src/components/mdx.tsx`, which may import Fumadocs; `snapshot.ts` and `synthetic-table.tsx` may not, and neither carries `'use client'` (they read the file system).
- The fixture `data/fixtures/report.parquet`, its sidecar `data/fixtures/report.expected.json`, and the target `report-build`.

**The contract between Python and the page.** Everything in this block is decided; nothing is left to the implementer.

The Parquet file has exactly these columns, in this order, no nulls, one row group, `pyarrow` default compression (snappy):

| Column   | Arrow type    | In `SyntheticRow` | Table header |
| -------- | ------------- | ----------------- | ------------ |
| `row_id` | `pa.int64()`  | `rowId: string`   | `row_id`     |
| `label`  | `pa.string()` | `label: string`   | `label`      |
| `value`  | `pa.int64()`  | `value: string`   | `value`      |

The rows are a constant `ROWS` in `write_report_fixture.py`. File order is page order. It is hand-written, not generated, and it does not import `mercury`, read `.env` or need the stack. The report snapshot is its own shape: it does not reuse the round-trip table, because the real report will read findings and marts, not the round-trip table.

| `row_id` | `label`      | `value`               | What it proves                                                     |
| -------- | ------------ | --------------------- | ------------------------------------------------------------------ |
| 0        | `zero`       | `0`                   | A falsy value still renders                                        |
| 1        | `small`      | `42`                  | The ordinary case                                                  |
| 2        | `negative`   | `-7`                  | The sign survives, since integers are signed                       |
| 3        | `above_2_53` | `9007199254740993`    | 2^53 + 1. `Number()` turns it into `9007199254740992`              |
| 4        | `int64_max`  | `9223372036854775807` | The upper bound. `String(Number(...))` gives `9223372036854776000` |

The script creates `data/fixtures/` (`mkdir(parents=True, exist_ok=True)`, since a fresh clone has no such folder), overwrites the file, and then writes the sidecar `report.expected.json` from the same `ROWS`: `{"columns": ["row_id", "label", "value"], "rows": [["0", "zero", "0"], ...]}`, every cell a string. The sidecar exists because `check_report.py` is standard library only and so can neither read Parquet nor import the writer.

`readSnapshot`:

- Resolves `path` against `process.cwd()`, which is `apps/web` under `pnpm --filter web build`. If the file is missing it throws an error that names the resolved path and says to run the fixture writer. The build fails; it never renders an empty table.
- Uses `hyparquet`. Read the README of the pinned version for the Node file reader and the row-object reader; do not assume the function names.
- Converts with `String()` on a `bigint`, never through `Number()`. It checks the types it receives and throws if `row_id` or `value` is not a `bigint`, or `label` is not a string. That check keeps a change in the writer or in the reader from degrading the values quietly.

The page and the table, which the check reads:

- The page is `content/docs/synthetic.mdx`, which Fumadocs serves at `/docs/synthetic/`: the default, so no redirect is involved and nothing breaks the scaffold's layout. The root `/` is not part of this task and no check reads it. If you want `/` to lead to the page, do not use `redirects()` in `next.config`: Next lists redirects as unsupported with `output: 'export'`. Use a small page at `/` that links to `/docs/synthetic/`, or `redirect()` from `next/navigation` in that page (check in the Next documentation that it exports as a static page before relying on it). The page holds the block formula `$$\bar{x} = \frac{1}{n}\sum_{i=1}^{n} x_i$$` and the table. Nothing else is required.
- `<table id="synthetic-table">`, a `<thead>` with one `<th>` per column (text as in the last column of the first table), a `<tbody>` with one `<tr>` per row and one `<td>` per cell. Each cell is one text node holding the string as is: no `toLocaleString`, no thousands separator, no wrapping element inside the cell.
- `next.config`: `output: 'export'` and `trailingSlash: true`. Without the second, Next writes `docs/synthetic.html`, which `python -m http.server`, S3 and CloudFront do not map from `/docs/synthetic`, so the exported files would fail the spec's "plain static file server" point. Set `images.unoptimized: true` only if the scaffold keeps `next/image`.
- Search is off in this phase (spec, out of scope): remove the search route handler (`/api/search` in the template, a route handler the export cannot serve) and turn search off in the provider. No server feature stays.

**Prove first, before the rest:** an MDX page of the pinned Fumadocs renders an async server component that reads a file at build time. If it cannot, stop and decide with the owner before building anything else on it; do not work around it in the page.

## Steps

- [x] **One pnpm workspace, at the root.** `apps/web` keeps no `pnpm-workspace.yaml` and no `pnpm-lock.yaml` of its own: the root `pnpm-workspace.yaml` lists `apps/web` (it lists `apps/pipelines` today, a Python package with no `package.json`; replace it), the root `pnpm-lock.yaml` is the only lock, and `allowBuilds` lives in the root file.
- [x] **Remove what the scaffold adds and the spec excludes:** ESLint (`eslint`, `eslint-config-next`, `eslint.config.mjs`, the `lint` script), since a JavaScript linter is not part of this phase (spec item 11); the sample pages and assets; a nested `AGENTS.md`, since the root one is the single rule file. `typescript` goes to `devDependencies`.
- [x] Pin what the version table does not list yet (Tailwind, `@types/*`, `katex`, `remark-math`, `rehype-katex`) and add those versions to the table.
- [x] The package is named `web` (`"name": "web"`), so that `pnpm --filter web build` selects it.
- [x] `write_report_fixture.py` writes the file and the sidecar as the contract says. It takes no arguments: the folder `data/fixtures/` is a constant of the script, and the page, the sidecar and the check all point at those fixed names. Nothing calls it with another path (the Makefile and CI run it bare), so an option would be dead code.
- [x] `snapshot.ts`, `synthetic-table.tsx` and the page as the contract says. `snapshot.ts` and the table import nothing from Fumadocs.
- [x] Math through `remark-math`, `rehype-katex` and the KaTeX stylesheet, with `katex` as a direct dependency so the stylesheet import resolves.
- [x] Remove the scaffold's sample pages, the search route and anything else that needs a server.
- [x] The build type-checks (spec item 11): the `next build` output shows the TypeScript step and which TypeScript ran. Confirm it is the pinned 7.0.2 and that Next 16.4.6 accepts that version. If it does not, that is a finding for the owner, not something to patch around. _As built (2026-12-09):_ neither `next build` nor `tsc --noEmit` prints the TypeScript version; `next build` prints only `Running TypeScript ... Finished TypeScript in 597ms`. The version was read from the install instead: `pnpm --filter web exec tsc -v` prints `Version 7.0.2`, resolved from `node_modules/.pnpm/typescript@7.0.2`, the same package `next` resolves from `apps/web`, and the build passes with it.
- [x] `check_report.py` uses the standard library only. It takes no arguments (the export folder is the constant `apps/web/out`) and runs these checks, collecting every failure before it exits non-zero (one message per failure, as task 3 does for variables):
  1. Parse `out/docs/synthetic/index.html` with `html.parser`. `#synthetic-table` has the headers of the sidecar and exactly its rows, same count, same order, each cell equal to the string in the sidecar.
  2. The forms that `Number()` would produce from the two large fixture values, `9007199254740992` (for `9007199254740993`) and `9223372036854776000` (for `9223372036854775807`), appear nowhere in the file. The exact values do appear, in the table.
  3. KaTeX: an element with class `katex`, an `<annotation encoding="application/x-tex">` holding the TeX of the formula, and no literal `$$` in the page text.
  4. Serve the folder in process, not through a `python -m http.server` subprocess: `ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(SimpleHTTPRequestHandler, directory=out))` in a thread. Port 0 asks the OS for a free port, so there is no race and no collision; read the port from `server.server_address`.
  5. Over HTTP: `GET /docs/synthetic/` answers 200 and holds the same table; the first `<script src>` and the first `<link rel="stylesheet">` of that page both answer 200 with a body.
  6. `server.shutdown()` and `server.server_close()` in `finally`. On success, print one line (rows checked, bytes of HTML) and exit 0.
- [x] `report-build`, with a `## comment`: run the fixture writer (`uv run python -m tools.stack.write_report_fixture`), delete `apps/web/out` so that a page removed from the source cannot survive in a stale export, `pnpm --filter web build`, then `uv run python -m tools.stack.check_report`. It needs neither the stack nor `.env`: both scripts run with `uv run`, without `--env-file` (fixed in task 11, see its evidence).
- [x] CI job `report`: checkout, `setup-uv`, `setup-node` (reads `.node-version`), `pnpm/action-setup`, `uv sync --all-packages --frozen` as the other jobs do (it brings the pinned `pyarrow`; accept the cost rather than add a second pin), `pnpm install --frozen-lockfile`, `make report-build`. No Compose, no `.env`.
- [x] `make docs-check` still passes with `apps/web` present. Leave its globs as they are (Markdown, YAML, JSON); add to `.prettierignore` only generated files that it picks up.

## Verify the check is real

- Replace `String()` with `Number()` in `snapshot.ts` once: `make report-build` must fail at the check, naming the lossy form. Restore.
- Add a deliberate type error to `snapshot.ts`: the build must fail. Restore.
- Rename the fixture: the build fails with the resolved path in the message. Restore.
- Run `make report-build` twice: the second run passes and `git status --short` lists nothing the build generated.

_As built (2026-12-09), all four run and restored:_ `Number()` in `snapshot.ts` fails at `check_report.py` with `Table does not match expected` and `Lossy integer 9007199254740992 found in the page` (the second message names the lossy form); a type error fails the build with `TS2322`; the fixture renamed after the writer ran (the writer runs first in `make report-build`, so the rename must come after it, then `pnpm build`) fails with `File not found on path "../../data/fixtures/report.parquet"`; two runs in a row pass and leave nothing in `git status`.

**Not in this task**, so that nobody wonders: charts, visual design, search, any real content, the retrieval date and git commit that [ADR-0012](../../adr/0012-nextjs-static-report-with-fumadocs.md) wants on every published page and its output size check (both arrive with the first real page, phase 08), and `basePath` (the site is served from a root).

**Stop rule:** if the export fails because of Fumadocs, follow the fallback in [ADR-0012](../../adr/0012-nextjs-static-report-with-fumadocs.md) instead of working around it. If `hyparquet` cannot read what `pyarrow` wrote, the ADR's own answer applies: change the writer options or the reader, and record which.

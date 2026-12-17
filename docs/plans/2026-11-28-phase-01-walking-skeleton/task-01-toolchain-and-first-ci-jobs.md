# Task 01: Toolchain and first CI jobs

- **Phase:** [01, walking skeleton](README.md)
- **Status:** done
- **Commit:** `build: pin the toolchain and add lint, type and unit jobs` (squashed into pull request #3)

## Files

create `pyproject.toml`, `.python-version`, `apps/pipelines/pyproject.toml`, `apps/pipelines/src/mercury/__init__.py`, `apps/pipelines/tests/unit/test_package.py`, `package.json`, `pnpm-workspace.yaml`, `.node-version`; modify `Makefile`, `lefthook.yml`, `.github/workflows/ci.yml`, `.prettierignore`, `.gitignore`, `CONTRIBUTING.md`.

## Produces

targets `lint`, `typecheck`, `test-unit`, `docs-check`, `docs-fmt`, `validate`; package `mercury`.

## Steps

- [x] Root `pyproject.toml`: workspace member `apps/pipelines`; dev group with Ruff, `pyright[nodejs]`, pytest, `dagster-graphql`; `[tool.ruff]` with `extend-exclude` for `.agents` and `tools/spikes`; `[tool.pyright]` with the same exclusions; `[tool.pytest.ini_options]` with an `integration` marker.
- [x] Package `pyproject.toml` with the runtime dependencies pinned as above (`dagster-dbt[dbt-core]`, not the `dbt` extra).
- [x] Write `test_package.py::test_imports` and `test_pinned_versions`, run `make test-unit`, then create the package.
- [x] `uv lock && uv sync --all-packages`. Then run `uv sync` inside `tools/spikes`: it must keep working as its own project.
- [x] Prettier in `package.json`; `docs-check`, `docs-fmt` and the lefthook command use `pnpm exec prettier`. Add `pnpm-lock.yaml` to `.prettierignore`.
- [x] lefthook: Ruff check and format on staged Python, which fix and restage the files; Pyright on the project, which fails the commit. Fail when a tool is missing, instead of skipping.
- [x] CI jobs `format`, `gitleaks`, `lint` (check and `format --check`), `typecheck`, `unit`. Each runs its make target; the gitleaks job installs the pinned binary and runs `make scan-secrets`. Pin every action.

## Verify

`make validate` passes. A badly formatted Python file is reformatted by the commit hook and the commit carries the formatted file; a Python file that fails Pyright blocks the commit.

## As built

- The hooks **fix** instead of failing: `ruff check --fix` and `ruff format` rewrite the staged Python and restage it. Only Pyright and gitleaks fail the commit. The hook list also carries `author` and `prettier`.
- `test_package.py` holds `test_imports` (every runtime distribution imports) and `test_pinned_versions` (the installed version equals the pin). Both belong here: they are the only guard that the lock file still matches the version table.
- Target `validate` groups `lint typecheck test-unit docs-check scan-secrets`.

# ADR-0011: Use Ruff for linting and formatting, and Pyright for type checking

- **Status**: Accepted
- **Date**: 2026-11-28
- **Deciders**: Leo Oliveira (owner)

## Context

Phase 01 requires a linter and a type checker in the hooks and in CI. No accepted ADR names them, and a new dependency needs one. The goal is one Python toolchain, run the same way in the editor, in the hooks and in CI.

Facts checked on 2026-11-28 on PyPI and in the Pyright repository:

- Ruff (0.17.6, MIT) is a linter and a code formatter.
- Pyright is a standards-based type checker. Its maintainers also maintain Pylance, and describe type checking as Pyright's part and editor features as Pylance's.
- The `pyright` package on PyPI (1.1.414, MIT) is a wrapper that runs the Node program. Its authors recommend the `nodejs` extra, which brings Node as a Python wheel, over downloading Node at run time.
- mypy (2.4.1, MIT) is the established alternative. `ty` is at 0.0.112.

## Decision

We will:

1. Use **Ruff** for linting and for formatting Python.
2. Use **Pyright** for type checking, installed as `pyright[nodejs]` and pinned as a `uv` development dependency.
3. Configure both once, in the repository root, and exclude `tools/spikes` and `.agents`.
4. Keep **Prettier** for Markdown, YAML, JSON and web files.

The strictness level and the rule sets are chosen in the phase 01 plan; changing them does not need a new ADR.

## Alternatives considered

- **mypy:** mature and widely known, but its results can differ from what the editor shows when the editor runs Pylance.
- **ty:** still on `0.0.x` versions.
- **Several tools for linting, import sorting and formatting:** more configuration and more versions to pin for the same result.

## Consequences

**Positive**

- One tool for lint and format, and one for types.
- The editor and CI use the same type-checking engine.

**Negative (accepted)**

- A Python type check depends on Node.
- The Pylance in the editor may bundle a different Pyright version from the pinned one.

## Failure modes and mitigations

| Failure                                  | Detection                          | Mitigation                                                      |
| ---------------------------------------- | ---------------------------------- | --------------------------------------------------------------- |
| Editor and CI report different errors    | An error appears in only one place | Align the editor with the pinned version                        |
| The type checker needs the network in CI | CI job fails on a clean runner     | Use the `nodejs` extra and cache dependencies                   |
| A dependency ships no usable types       | Type errors at its boundary        | Narrow ignores with a stated reason, never disable a whole rule |

## Observability plan

Lint and type check are separate CI jobs, so a failure names its tool.

## Revisit triggers

- `ty` reaches a stable release and the type check becomes slow enough to matter.
- Pyright and the editor diverge in ways pinning does not fix.

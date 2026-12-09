# web

Static Next.js report shell for Mercury ([Fumadocs](https://fumadocs.dev), `output: 'export'`).

```bash
pnpm --filter web dev
pnpm --filter web build
```

From the repo root, `make report-build` writes fixtures, builds, and runs `check_report.py`.

Content lives under `content/docs/`. Shared layout options are in `src/lib/layout.shared.tsx`; the content adapter is `src/lib/source.ts`.

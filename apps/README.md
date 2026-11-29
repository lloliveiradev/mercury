# apps/

Deployable pieces. Each subfolder is one unit that runs on its own. Apps wire libraries together and hold almost no business logic; logic lives in `libs/`. Apps depend on libs, never the reverse.

| App         | Role                                                                                          | Created in           |
| ----------- | --------------------------------------------------------------------------------------------- | -------------------- |
| `pipelines` | Dagster project (Python) and the dbt project                                                  | phase 01             |
| `web`       | Next.js app: the static report from the findings snapshot, later exploration pages (ADR-0012) | phase 01 (shell), 08 |

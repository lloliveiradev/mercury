from importlib import import_module
from importlib.metadata import version

IMPORTS = [
    "mercury",
    "dbt",
    "dbt.adapters.clickhouse",
    "dagster",
    "dagster_dbt",
    "clickhouse_connect",
    "psycopg",
    "sqlalchemy",
    "alembic",
    "pyarrow",
    "boto3",
    "uuid_utils",
    "dagster_webserver",
    "dagster_postgres",
]

PINNED = {
    "dbt-core": "1.12.7",
    "dbt-clickhouse": "1.10.4",
    "dagster": "1.13.32",
    "dagster-dbt": "0.29.32",
    "clickhouse-connect": "1.13.0",
    "psycopg": "3.3.9",
    "sqlalchemy": "2.1.9",
    "alembic": "1.20.1",
    "pyarrow": "26.0.1",
    "boto3": "1.44.13",
    "uuid-utils": "1.3.0",
    "dagster-webserver": "1.13.32",
    "dagster-postgres": "0.29.32",
}


def test_imports():
    for mod in IMPORTS:
        import_module(mod)


def test_pinned_versions():
    for dist, expected in PINNED.items():
        assert version(dist) == expected

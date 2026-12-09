import dagster as dg

from mercury.resources import ClickHouseResource, ObjectStoreResource, PostgresResource


@dg.definitions
def defs() -> dg.Definitions:
    return dg.Definitions(
        resources={
            "postgres": PostgresResource(
                host=dg.EnvVar("POSTGRES_HOST"),
                port=dg.EnvVar.int("POSTGRES_PORT"),
                user=dg.EnvVar("POSTGRES_USER"),
                password=dg.EnvVar("POSTGRES_PASSWORD"),
                db=dg.EnvVar("POSTGRES_DB"),
            ),
            "clickhouse": ClickHouseResource(
                host=dg.EnvVar("CLICKHOUSE_HOST"),
                port=dg.EnvVar.int("CLICKHOUSE_PORT"),
                user=dg.EnvVar("CLICKHOUSE_USER"),
                password=dg.EnvVar("CLICKHOUSE_PASSWORD"),
                db=dg.EnvVar("CLICKHOUSE_DB"),
            ),
            "object_store": ObjectStoreResource(
                endpoint=dg.EnvVar("S3_ENDPOINT_URL"),
                access_key=dg.EnvVar("S3_ACCESS_KEY_ID"),
                secret_key=dg.EnvVar("S3_SECRET_ACCESS_KEY"),
                bucket=dg.EnvVar("S3_BUCKET"),
            ),
        },
    )

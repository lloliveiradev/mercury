from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from sqlalchemy.engine import URL


@dataclass(frozen=True)
class PostgresSettings:
    host: str | None
    port: int | None
    user: str | None
    password: str | None
    db: str | None

    @property
    def sqlalchemy_url(self) -> URL:
        return URL.create(
            "postgresql+psycopg",
            username=self.user,
            password=self.password,
            host=self.host,
            port=self.port,
            database=self.db,
        )


@dataclass(frozen=True)
class ClickhouseSettings:
    host: str | None
    port: int | None
    user: str | None
    password: str | None
    db: str | None

    @property
    def sqlalchemy_url(self) -> URL:
        return URL.create(
            "clickhousedb+connect",
            username=self.user,
            password=self.password,
            host=self.host,
            port=self.port,
            database=self.db,
            query={},
        )


@dataclass(frozen=True)
class S3Settings:
    endpoint: str | None
    access_key: str | None
    secret_key: str | None
    bucket: str | None


@dataclass(frozen=True)
class Settings:
    postgres: PostgresSettings
    clickhouse: ClickhouseSettings
    s3: S3Settings


ENV_VAR_DEFS: dict[str, type] = {
    "POSTGRES_HOST": str,
    "POSTGRES_PORT": int,
    "POSTGRES_USER": str,
    "POSTGRES_PASSWORD": str,
    "POSTGRES_DB": str,
    "DAGSTER_POSTGRES_DB": str,
    "CLICKHOUSE_HOST": str,
    "CLICKHOUSE_PORT": int,
    "CLICKHOUSE_USER": str,
    "CLICKHOUSE_PASSWORD": str,
    "CLICKHOUSE_DB": str,
    "S3_ENDPOINT_URL": str,
    "S3_PORT": int,
    "S3_FILER_PORT": int,
    "S3_ACCESS_KEY_ID": str,
    "S3_SECRET_ACCESS_KEY": str,
    "S3_BUCKET": str,
}


class MissingSettingsError(Exception):
    def __init__(self, missing_keys: list[str]):
        self.missing_keys = sorted(missing_keys)
        super().__init__(f"Missing settings: {self.missing_keys}")


class InvalidSettingsError(Exception):
    def __init__(self, invalid_values: list[str]):
        self.invalid_values = sorted(invalid_values)
        super().__init__(f"Invalid settings: {self.invalid_values}")


def _validate_settings(environ: Mapping[str, str | None]) -> dict[str, Any]:
    missing_keys: set[str] = set()
    invalid_values: set[str] = set()
    validated: dict[str, Any] = {}

    for key, var_type in ENV_VAR_DEFS.items():
        if key not in environ:
            missing_keys.add(key)
            continue

        if environ.get(key) is None or environ.get(key) == "":
            invalid_values.add(key)
            continue

        try:
            validated[key] = var_type(environ.get(key))
        except ValueError:
            invalid_values.add(key)

    if missing_keys:
        raise MissingSettingsError(list(missing_keys))
    if invalid_values:
        raise InvalidSettingsError(list(invalid_values))

    return validated


def load_settings(environ: Mapping[str, str | None]) -> Settings:
    validated = _validate_settings(environ)

    settings = Settings(
        postgres=PostgresSettings(
            host=validated.get("POSTGRES_HOST"),
            port=validated.get("POSTGRES_PORT"),
            user=validated.get("POSTGRES_USER"),
            password=validated.get("POSTGRES_PASSWORD"),
            db=validated.get("POSTGRES_DB"),
        ),
        clickhouse=ClickhouseSettings(
            host=validated.get("CLICKHOUSE_HOST"),
            port=validated.get("CLICKHOUSE_PORT"),
            user=validated.get("CLICKHOUSE_USER"),
            password=validated.get("CLICKHOUSE_PASSWORD"),
            db=validated.get("CLICKHOUSE_DB"),
        ),
        s3=S3Settings(
            endpoint=validated.get("S3_ENDPOINT_URL"),
            access_key=validated.get("S3_ACCESS_KEY_ID"),
            secret_key=validated.get("S3_SECRET_ACCESS_KEY"),
            bucket=validated.get("S3_BUCKET"),
        ),
    )

    return settings

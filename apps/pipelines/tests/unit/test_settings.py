from collections.abc import Mapping

import pytest
from mercury.settings import (
    ENV_VAR_DEFS,
    ClickhouseSettings,
    InvalidSettingsError,
    MissingSettingsError,
    PostgresSettings,
    S3Settings,
    Settings,
    load_settings,
)


@pytest.fixture
def environ() -> dict[str, str]:
    return {
        k: "1" if t is int else f"fake-{k.lower()}" for k, t in ENV_VAR_DEFS.items()
    }


def test_load_settings_reads_all_values(environ: dict[str, str]):
    settings = load_settings(environ)
    assert isinstance(settings, Settings)
    assert isinstance(settings.postgres, PostgresSettings)
    assert settings.postgres.host == "fake-postgres_host"
    assert settings.postgres.port == 1
    assert settings.postgres.user == "fake-postgres_user"
    assert settings.postgres.password == "fake-postgres_password"
    assert settings.postgres.db == "fake-postgres_db"
    assert isinstance(settings.clickhouse, ClickhouseSettings)
    assert settings.clickhouse.host == "fake-clickhouse_host"
    assert settings.clickhouse.port == 1
    assert settings.clickhouse.user == "fake-clickhouse_user"
    assert settings.clickhouse.password == "fake-clickhouse_password"
    assert settings.clickhouse.db == "fake-clickhouse_db"
    assert isinstance(settings.s3, S3Settings)
    assert settings.s3.endpoint == "fake-s3_endpoint_url"
    assert settings.s3.access_key == "fake-s3_access_key_id"
    assert settings.s3.secret_key == "fake-s3_secret_access_key"
    assert settings.s3.bucket == "fake-s3_bucket"


def test_load_settings_lists_every_missing_name(environ: dict[str, str]):
    fk_environ: Mapping[str, str | None] = environ.copy()
    TO_DELETE = ["POSTGRES_HOST", "POSTGRES_PORT"]
    for key in TO_DELETE:
        if key not in ENV_VAR_DEFS.keys():
            pytest.fail(f"Variable is not valid anymore for this test: {key}")
        del fk_environ[key]

    with pytest.raises(MissingSettingsError) as raised:
        load_settings(fk_environ)
    assert raised.value.missing_keys == sorted(TO_DELETE)


def test_load_settings_lists_every_invalid_value(environ: dict[str, str]):
    fk_environ: Mapping[str, str | None] = dict(environ.copy())
    fk_environ["POSTGRES_HOST"] = ""
    fk_environ["POSTGRES_PORT"] = None
    fk_environ["CLICKHOUSE_PORT"] = "x123"
    with pytest.raises(InvalidSettingsError) as raised:
        load_settings(fk_environ)
    assert raised.value.invalid_values == sorted(
        [
            "POSTGRES_HOST",
            "POSTGRES_PORT",
            "CLICKHOUSE_PORT",
        ]
    )

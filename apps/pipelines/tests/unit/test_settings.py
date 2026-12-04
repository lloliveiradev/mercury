import os
from collections.abc import Mapping

import dotenv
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

dotenv.load_dotenv()


def test_load_settings_reads_all_values():
    settings = load_settings(os.environ)
    assert isinstance(settings, Settings)
    assert isinstance(settings.postgres, PostgresSettings)
    assert settings.postgres.host is not None
    assert settings.postgres.port is not None
    assert settings.postgres.user is not None
    assert settings.postgres.password is not None
    assert settings.postgres.db is not None
    assert isinstance(settings.clickhouse, ClickhouseSettings)
    assert settings.clickhouse.host is not None
    assert settings.clickhouse.port is not None
    assert settings.clickhouse.user is not None
    assert settings.clickhouse.password is not None
    assert settings.clickhouse.db is not None
    assert isinstance(settings.s3, S3Settings)
    assert settings.s3.endpoint is not None
    assert settings.s3.access_key is not None
    assert settings.s3.secret_key is not None
    assert settings.s3.bucket is not None


def test_load_settings_lists_every_missing_name():
    fk_environ: Mapping[str, str | None] = os.environ.copy()
    TO_DELETE = ["POSTGRES_HOST", "POSTGRES_PORT"]
    for key in TO_DELETE:
        if key not in ENV_VAR_DEFS.keys():
            pytest.fail(f"Variable is not valid anymore for this test: {key}")
        del fk_environ[key]

    with pytest.raises(MissingSettingsError) as raised:
        load_settings(fk_environ)
    assert set(raised.value.missing_keys) == set(TO_DELETE)


def test_load_settings_lists_every_invalid_value():
    fk_environ: Mapping[str, str | None] = dict(os.environ.copy())
    fk_environ["POSTGRES_PORT"] = None
    with pytest.raises(InvalidSettingsError):
        load_settings(fk_environ)

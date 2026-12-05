import os
from collections.abc import Generator
from pathlib import Path

import boto3
import clickhouse_connect as chn
import pytest
from alembic import command
from alembic.config import Config
from botocore.config import Config as BotoConfig
from clickhouse_connect.driver.client import Client
from mercury.clickhouse.apply_ddl import apply_ddl
from mercury.db.models import Base
from mercury.resources import ClickHouseResource, ObjectStoreResource, PostgresResource
from mercury.settings import (
    ClickhouseSettings,
    PostgresSettings,
    Settings,
    load_settings,
)
from sqlalchemy import Connection, Engine, NullPool, create_engine, text
from sqlalchemy.engine import URL
from sqlalchemy.orm import Session, sessionmaker


@pytest.fixture(scope="session")
def settings() -> Settings:
    env = os.environ.copy()
    env["POSTGRES_DB"] = f"{env['POSTGRES_DB']}_test"
    env["CLICKHOUSE_DB"] = f"{env['CLICKHOUSE_DB']}_test"
    env["S3_BUCKET"] = f"{env['S3_BUCKET']}-test"
    return load_settings(env)


# ==============================================================================
# POSTGRES SETUP
# ==============================================================================
PIPELINES = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="session")
def pg_test_url() -> Generator[URL]:
    """Create a test Postgres database for the test session and drop it at the end."""
    base_pg = load_settings(os.environ).postgres
    test_db = f"{base_pg.db}_test"

    # Connect to the administrative 'postgres' database to create/drop databases
    admin_url = base_pg.sqlalchemy_url.set(database="postgres")
    admin_engine = create_engine(admin_url, isolation_level="AUTOCOMMIT")

    with admin_engine.connect() as conn:
        res = conn.execute(
            text(f"SELECT 1 FROM pg_database WHERE datname = '{test_db}'")
        )
        if res.fetchone() is None:
            conn.execute(text(f'CREATE DATABASE "{test_db}"'))

    test_url = base_pg.sqlalchemy_url.set(database=test_db)

    try:
        yield test_url
    finally:
        with admin_engine.connect() as conn:
            conn.execute(
                text("""
                    SELECT pg_terminate_backend(pid)
                    FROM pg_stat_activity
                    WHERE datname = :db_name AND pid <> pg_backend_pid()
                    """),
                {"db_name": test_db},
            )
            conn.execute(text(f'DROP DATABASE IF EXISTS "{test_db}"'))
        admin_engine.dispose()


@pytest.fixture(scope="session")
def alembic_cfg(pg_test_url: URL) -> Config:
    cfg = Config(str(PIPELINES / "alembic.ini"))
    cfg.set_main_option(
        "script_location",
        str(PIPELINES / "src" / "mercury" / "db" / "migrations"),
    )
    cfg.set_main_option("prepend_sys_path", str(PIPELINES / "src"))
    cfg.set_main_option(
        "sqlalchemy.url",
        pg_test_url.render_as_string(hide_password=False),
    )
    return cfg


@pytest.fixture(scope="session")
def pg_engine(alembic_cfg: Config, pg_test_url: URL) -> Generator[Engine]:
    """Create the Engine and apply all tables (ORM + Core) via Base.metadata."""
    engine = create_engine(pg_test_url, poolclass=NullPool)
    command.upgrade(alembic_cfg, "head")

    try:
        yield engine
    finally:
        Base.metadata.drop_all(engine)
        engine.dispose()


@pytest.fixture(scope="function")
def pg_session(pg_engine: Engine) -> Generator[Session]:
    """
    Provide an isolated session for each test using SAVEPOINT / ROLLBACK automatically.
    Thus, a test does not dirty the data of the next test and does not need to recreate
    the database.
    """
    connection = pg_engine.connect()
    transaction = connection.begin()
    SessionLocal = sessionmaker(
        bind=connection, join_transaction_mode="create_savepoint"
    )
    session = SessionLocal()

    try:
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()


@pytest.fixture(scope="session")
def pg_resource(settings: Settings) -> PostgresResource:
    pg_settings: PostgresSettings = settings.postgres
    return PostgresResource(
        host=str(pg_settings.host),
        port=pg_settings.port or 5432,
        user=str(pg_settings.user),
        password=str(pg_settings.password),
        db=str(pg_settings.db),
    )


# ==============================================================================
# CLICKHOUSE SETUP
# ==============================================================================


@pytest.fixture(scope="session")
def ch_test_url() -> Generator[URL]:
    """Create a ClickHouse database for the test session and drop it at the end."""
    base_ch = load_settings(os.environ).clickhouse
    test_db = f"{base_ch.db}_test"

    admin_url = base_ch.sqlalchemy_url.set(database="default")
    admin_engine = create_engine(admin_url)

    with admin_engine.connect() as conn:
        conn.execute(text(f"CREATE DATABASE IF NOT EXISTS {test_db}"))

    test_url = base_ch.sqlalchemy_url.set(database=test_db)

    try:
        yield test_url
    finally:
        with admin_engine.connect() as conn:
            conn.execute(text(f"DROP DATABASE IF EXISTS {test_db}"))
        admin_engine.dispose()


@pytest.fixture(scope="session")
def ch_engine(ch_test_url: URL) -> Generator[Engine]:
    """Apply all .sql files in ddl/ to the ClickHouse test database."""
    engine = create_engine(ch_test_url)

    ddl_dir = (
        Path(__file__).resolve().parents[2] / "src" / "mercury" / "clickhouse" / "ddl"
    )
    apply_ddl(engine=engine, directory=ddl_dir)

    try:
        yield engine
    finally:
        engine.dispose()


@pytest.fixture(scope="function")
def ch_conn(ch_engine: Engine) -> Generator[Connection]:
    """
    Provide a clean connection for each test and truncate the tables
    after each test to avoid data leakage between tests.
    """
    with ch_engine.connect() as conn:
        try:
            yield conn
        finally:
            tables = conn.execute(text("SHOW TABLES")).scalars().all()
            for table in tables:
                conn.execute(text(f"TRUNCATE TABLE IF EXISTS {table}"))


@pytest.fixture(scope="session")
def ch_client(ch_engine: Engine) -> Generator[Client]:
    """
    A native clickhouse_connect client bound to the same test database and
    schema that `ch_engine` already created and migrated via `apply_ddl`.
    Depending on `ch_engine` keeps there being a single owner of that
    database's lifecycle and schema (Int64 columns, per the DDL), instead of
    a second fixture recreating it with a different, incompatible schema.
    """
    base_ch = load_settings(os.environ).clickhouse
    test_db = f"{base_ch.db}_test"
    client = chn.get_client(
        host=base_ch.host,
        port=base_ch.port,
        username=base_ch.user,
        password=str(base_ch.password),
        database=test_db,
    )
    try:
        yield client
    finally:
        client.close()


@pytest.fixture(scope="session")
def ch_resource(settings: Settings) -> ClickHouseResource:
    ch_settings: ClickhouseSettings = settings.clickhouse
    return ClickHouseResource(
        host=str(ch_settings.host),
        port=ch_settings.port or 8123,
        user=str(ch_settings.user),
        password=str(ch_settings.password),
        db=str(ch_settings.db),
    )


# ==============================================================================
# S3 SETUP
# ==============================================================================
S3_BUCKET = "mercury-test"


@pytest.fixture(scope="session")
def s3_client():
    s3_settings = load_settings(os.environ).s3.__dict__
    client = boto3.client(
        "s3",
        endpoint_url=s3_settings["endpoint"],
        aws_access_key_id=s3_settings["access_key"],
        aws_secret_access_key=s3_settings["secret_key"],
        config=BotoConfig(s3={"addressing_style": "path"}),
    )
    try:
        client.create_bucket(Bucket=S3_BUCKET)
    except client.exceptions.BucketAlreadyOwnedByYou:
        pass
    try:
        yield client
    finally:
        resp = client.list_objects_v2(Bucket=S3_BUCKET)
        objects = resp.get("Contents", [])
        if len(objects) > 0:
            client.delete_objects(
                Bucket=S3_BUCKET,
                Delete={"Objects": [{"Key": obj["Key"]} for obj in objects]},
            )
        client.delete_bucket(Bucket=S3_BUCKET)


@pytest.fixture(scope="session")
def s3_resource(s3_client) -> ObjectStoreResource:
    s3_settings = load_settings(os.environ).s3.__dict__
    return ObjectStoreResource(
        endpoint=s3_settings["endpoint"],
        access_key=s3_settings["access_key"],
        secret_key=s3_settings["secret_key"],
        bucket=S3_BUCKET,
    )

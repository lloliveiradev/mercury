import os
from collections.abc import Generator
from pathlib import Path

import boto3
import pytest
from alembic import command
from alembic.config import Config
from botocore.config import Config as BotoConfig
from mercury.clickhouse.apply_ddl import apply_ddl
from mercury.db.models import Base
from mercury.resources import ObjectStoreResource
from mercury.settings import load_settings
from sqlalchemy import Connection, Engine, create_engine, text
from sqlalchemy.engine import URL
from sqlalchemy.orm import Session, sessionmaker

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
    engine = create_engine(pg_test_url)

    # Create all tables registered in Base.metadata (ORM + Core Tables)
    command.upgrade(alembic_cfg, "head")
    # Base.metadata.create_all(engine)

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

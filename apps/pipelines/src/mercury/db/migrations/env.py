import os
from collections.abc import Iterable
from logging.config import fileConfig

from alembic import context
from alembic.operations.ops import MigrationScript
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from mercury.db.models import Base
from mercury.settings import load_settings
from sqlalchemy import engine_from_config, pool

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

if not config.get_main_option("sqlalchemy.url"):
    settings = load_settings(os.environ)
    config.set_main_option(
        "sqlalchemy.url",
        settings.postgres.sqlalchemy_url.render_as_string(hide_password=False),
    )

target_metadata = Base.metadata

POSTGIS_REFLECTION_IGNORE = frozenset({"spatial_ref_sys"})


def include_object(object, name, type_, reflected, compare_to):
    if type_ == "table" and name in POSTGIS_REFLECTION_IGNORE:
        return False
    # PostGIS catalog views (compare with what appears in the database)
    if type_ == "view" and name in POSTGIS_REFLECTION_IGNORE:
        return False
    return True


def process_revision_directives(
    context: MigrationContext,
    revision: str | Iterable[str | None] | Iterable[str],
    directives: list[MigrationScript],
) -> None:
    """Generate sequential IDs (0001, 0002, 0003...) based on the last revision."""
    if getattr(config.cmd_opts, "autogenerate", False):
        script = directives[0]
        if script.upgrade_ops is not None and script.upgrade_ops.is_empty():
            directives[:] = []
            return

    script_dir = ScriptDirectory.from_config(config)
    head_rev = script_dir.get_current_head()
    new_rev_id = 1 if head_rev is None else int(head_rev) + 1

    for directive in directives:
        directive.rev_id = f"{new_rev_id:04d}"


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode.

    This configures the context with just a URL
    and not an Engine, though an Engine is acceptable
    here as well.  By skipping the Engine creation
    we don't even need a DBAPI to be available.

    Calls to context.execute() here emit the given string to the
    script output.

    """
    url = config.get_main_option("sqlalchemy.url")
    if not url:
        url = settings.postgres.sqlalchemy_url.render_as_string(hide_password=False)
    config.set_main_option("sqlalchemy.url", url)
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        include_object=include_object,
        process_revision_directives=process_revision_directives,
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode.

    In this scenario we need to create an Engine
    and associate a connection with the context.

    """
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            include_object=include_object,
            process_revision_directives=process_revision_directives,
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()

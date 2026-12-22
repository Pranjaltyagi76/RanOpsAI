"""Alembic environment.

Migrations use the direct (non-pooled) Neon connection: PgBouncer transaction pooling does not
suit DDL and long migration sessions (context/deployment.md §7).
"""

from logging.config import fileConfig

from sqlalchemy import create_engine, pool

from alembic import context
from app.core.config import get_settings
from app.db.base import Base
from app.models import evaluation, public  # noqa: F401  (registers every table on Base.metadata)

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def include_name(name: str | None, type_: str, _parent_names: dict[str, str | None]) -> bool:
    """Compare only our schemas (None is `public`); ignore any the database host manages."""
    return type_ != "schema" or name in (None, evaluation.SCHEMA)


def _database_url() -> str:
    url = get_settings().migration_database_url
    if not url:
        raise RuntimeError("Set DIRECT_DATABASE_URL (or DATABASE_URL) before running migrations.")
    return url


def run_migrations_offline() -> None:
    """Emit SQL to stdout without a database connection (`alembic upgrade head --sql`)."""
    context.configure(
        url=_database_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        include_schemas=True,
        include_name=include_name,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    engine = create_engine(_database_url(), poolclass=pool.NullPool)
    with engine.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            include_schemas=True,
            include_name=include_name,
            compare_type=True,
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()

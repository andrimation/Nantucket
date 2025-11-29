import sys
from pathlib import Path

# /app/alembic/env.py -> /app
BASE_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE_DIR))

from logging.config import fileConfig
from sqlalchemy import engine_from_config, pool
from alembic import context

# Importujemy naszą bazę i URL
from backend.app.database import Base, DATABASE_URL
from backend.app.models import User,Task
# (lub inne modele)
target_metadata = Base.metadata

# Alembic config
config = context.config

# 💥 KLUCZOWA LINIJKA: nadpisujemy URL ZANIM powstaną engine/section
config.set_main_option("sqlalchemy.url", DATABASE_URL)

# Logging
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Metadata modeli
target_metadata = Base.metadata


def run_migrations_online():
    connectable = engine_from_config(
        config.get_section(config.config_ini_section),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_types=True,
            compare_server_default=True,
        )

        with context.begin_transaction():
            context.run_migrations()


run_migrations_online()

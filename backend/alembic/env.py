import sys
import os
from logging.config import fileConfig

from sqlalchemy import engine_from_config, pool
from alembic import context

# Ścieżka do katalogu /app/app
# BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
# APP_DIR = os.path.join(BASE_DIR, "app")
# sys.path.insert(0, APP_DIR)  <-- Zmień tę sekcję!

# ZMIANA: Dodajemy katalog GŁÓWNY projektu (/app) do ścieżki
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, PROJECT_ROOT)


# Importy z app/
# from database import Base, DATABASE_URL <-- Poprzednie, absolutne
# import models   # <-- Poprzednie

# ZMIANA: Używamy teraz importów pakietowych (zaczynając od app.)
from app.database import Base, DATABASE_URL
from app import models

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def run_migrations_offline():
    context.configure(
        url=DATABASE_URL,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online():
    configuration = config.get_section(config.config_ini_section)
    configuration["sqlalchemy.url"] = DATABASE_URL
    connectable = engine_from_config(
        configuration,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()

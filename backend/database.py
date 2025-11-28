import os
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base

# bierzemy URL z env (ustawiony w docker-compose)
DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql+psycopg2://app_user:app_pass@db:5432/app_db",  # fallback na wszelki wypadek
)

engine = create_engine(DATABASE_URL)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()


# dependency dla FastAPI – dostajemy sesję DB w endpointach
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

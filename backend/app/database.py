import os
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base

# bierzemy URL z env (ustawiony w docker-compose)
DATABASE_URL = os.getenv(
    "DATABASE_URL"  # fallback na wszelki wypadek
)

# engine = create_engine(
#     DATABASE_URL,
#     pool_size=30,
#     max_overflow=60,
#     pool_timeout=30,
#     pool_pre_ping=True,
# )
#  Ciut mniej
engine = create_engine(
    DATABASE_URL,
    pool_size=25,
    max_overflow=50,
    pool_timeout=30,
    pool_pre_ping=True,
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()


# dependency dla FastAPI – dostajemy sesję DB w endpointach
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

from sqlalchemy import Column, Integer, String, ForeignKey
from sqlalchemy.orm import relationship
from pydantic import BaseModel

from .database import Base


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String, unique=True, index=True, nullable=False)
    userdata = Column(String, unique=True, index=True, nullable=True)
    email = Column(String, unique=True, index=True, nullable=True)
    phone = Column(String, unique=True, index=True, nullable=True)

    paymentDate = Column(String, unique=True, index=True, nullable=True)

    password_hash = Column(String, nullable=False)

    # relacja 1-wiele: user → tasks
    tasks = relationship("Task", back_populates="owner", cascade="all, delete-orphan")

class UserPrint(BaseModel):
    id: int
    username: str

    class Config:
        from_attributes = True


class Task(Base):
    __tablename__ = "tasks"

    id = Column(Integer, primary_key=True, index=True)

    # np. para tradingowa, typ strategii itp.
    symbol = Column(String, nullable=False)
    description = Column(String, nullable=True)

    owner_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    owner = relationship("User", back_populates="tasks")

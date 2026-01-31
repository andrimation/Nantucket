from sqlalchemy import Column, Integer, String, ForeignKey,Numeric,Float,Boolean
from sqlalchemy.dialects.mysql import DOUBLE
from sqlalchemy.orm import relationship
from sqlalchemy.sql import expression
from pydantic import BaseModel
from decimal import Decimal
from pydantic import BaseModel
from typing import List, Optional
from datetime import datetime
from sqlalchemy import (
    Column,
    Integer,
    String,
    Boolean,
    DateTime,
    Index
)


from .database import Base

class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String, unique=True, index=True, nullable=False)
    email = Column(String, unique=True, index=True, nullable=True)
    phone = Column(String, unique=True, index=True, nullable=True)
    password_hash = Column(String, nullable=False)
    is_active = Column(Boolean, nullable=False,default=False,server_default=expression.false())

    # 🔑 AKTYWACJA KONTA
    activation_token = Column(String, nullable=True)
    activation_token_expires = Column(DateTime(timezone=True), nullable=True)
    forgot_password_token = Column(String, nullable=True)
    forgot_password_token_expires = Column(DateTime(timezone=True), nullable=True)

    # Forgot Password
    __table_args__ = (
        Index("ix_users_activation_token","activation_token"),
        Index("ix_users_forgot_password_token","forgot_password_token")
    )

    APIKeyPublic = Column(String, unique=False,index=False,nullable=True)
    APIKeyPrivate = Column(String, unique=False,index=False,nullable=True)

    stripe_customer_id = Column(String, unique=True, index=True, nullable=True)
    subscription_id = Column(String, unique=True, index=True, nullable=True)
    subscription_status = Column(String, unique=False, index=True, nullable=True)
    subscription_type = Column(String, unique=False, index=True, nullable=True)

    terms_accepted  = Column(Boolean, nullable=False,default=False,server_default=expression.false())
    terms_accepted_version = Column(String, unique=False, index=True, nullable=True)
    terms_accepted_date = Column(DateTime(timezone=True), nullable=True)

    registered_from_ip = Column(String, unique=False,index=False,nullable=True)

    # relacja 1-wiele: user → tasks
    tasks = relationship("Task", back_populates="owner", cascade="all, delete-orphan")

class UserPrint(BaseModel):
    id: int
    username: str
    email: str | None = None
    phone: str | None = None
    stripe_customer_id: str | None = None
    subscription_id: str | None = None
    subscription_status: str | None = None
    subscription_type: str | None = None

    class Config:
        from_attributes = True

class UserResponseWithAPI(BaseModel):
    id: int
    APIKeyPublic: str | None = None
    APIKeyPrivate: str | None = None
    subscription_type: str | None = None

    # pozwala na automatyczny odczyt z bazy
    class Config:
        from_attributes = True

class RegisterRequest(BaseModel):
    username: str
    password: str
    email: str
    phone: str
    terms_accepted: bool
    terms_accepted_version: str


class BinanceApiKeys(BaseModel):
    api_key_public: str
    api_key_private: str

class Task(Base):
    __tablename__ = "tasks"

    id = Column(Integer, primary_key=True, index=True)
    owner_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    owner = relationship("User", back_populates="tasks")

    status = Column(String,nullable=False,server_default=expression.text("'active'"))
    task_fail_reason = Column(String,nullable=False,server_default=expression.text("''"))

    pair = Column(String, unique=False,index=True,nullable=False)
    coin_amount_to_sell = Column(Numeric(30, 18), nullable=False)
    coin_amount_to_buy_in_trade_currency = Column(Numeric(18, 8), nullable=False)
    coin_buy_or_sell_price = Column(Numeric(30, 18), nullable=False)
    current_profit_percentage = Column(Float, nullable=False)
    price_tick_size = Column(Numeric(30, 18), nullable=False)
    if_one_sell = Column(Boolean,nullable=False)
    # coolDownStoper = Column(Integer, nullable=False,default=60) <- puki co skip
    sell_or_buy = Column(String, unique=False,index=True,nullable=False)

    minimum_profit_percentage = Column(Float, nullable=False)
    maximum_buy_negative_percentage = Column(Float, nullable=False)

    sell_lock_level_step = Column(Float, nullable=False)
    sell_trigger_minus = Column(Float, nullable=False)
    sell_start_lock = Column(Float, nullable=False)
    buy_lock_level_step = Column(Float, nullable=False)
    buy_trigger_minus = Column(Float, nullable=False)
    buy_start_lock = Column(Float, nullable=False)

    use_absolute_stop_loss = Column(Boolean,nullable=False,default=False,server_default=expression.false())
    absolute_stop_loss_value = Column(Float, nullable=False,server_default=expression.text("0.0"))

    task_creation_date = Column(DateTime(timezone=True), nullable=True)
    task_auto_delete = Column(Boolean,nullable=False,server_default=expression.text("false"))
    task_auto_delete_time = Column(Float, nullable=True,server_default=expression.text("0.0"))

    use_advanced_bot = Column(Boolean,nullable=False,server_default=expression.text("false"))

    # Ulepszenie cooldowna - zapisuje ostatni stan ?
    # coolDownSeconds = Column(Integer, nullable=False, default=3600)
    # lastExecutionTimestamp = Column(Integer, nullable=True)  # unix time

class CreateTaskReq(BaseModel):
    pair: str
    status: str
    task_fail_reason: str
    coin_amount_to_sell: Decimal
    coin_amount_to_buy_in_trade_currency: Decimal
    coin_buy_or_sell_price: Decimal
    current_profit_percentage: float
    minimum_profit_percentage: float
    maximum_buy_negative_percentage: float

    sell_lock_level_step: float
    sell_trigger_minus: float
    sell_start_lock: float

    buy_lock_level_step: float
    buy_trigger_minus: float
    buy_start_lock: float

    sell_or_buy: str
    if_one_sell: bool
    price_tick_size: Decimal

    use_absolute_stop_loss: bool
    absolute_stop_loss_value: float

    use_advanced_bot: bool

    class Config:
        from_attributes = True

class TaskResponse(CreateTaskReq):
    id: int
    owner_id: int
    task_auto_delete: Optional[bool]
    task_creation_date:Optional[datetime]
    task_auto_delete_time: Optional[float]

    # pozwala na automatyczny odczyt z bazy
    class Config:
        from_attributes = True

class TaskListResponse(BaseModel):
    tasks: list[TaskResponse]

class TaskUpdateRemoveRequest(BaseModel):
    create: Optional[List[CreateTaskReq]] = []
    update: Optional[List[TaskResponse]] = []
    execute: Optional[List[int]] = []
    remove: Optional[List[int]] = []

class TaskResponseLight(BaseModel):
    id: int
    pair: str
    status: str
    task_fail_reason: str
    coin_amount_to_sell: Decimal
    coin_amount_to_buy_in_trade_currency: Decimal
    coin_buy_or_sell_price: Decimal
    current_profit_percentage: float
    current_trailing_level: int

    sell_or_buy: str
    if_one_sell: bool

    use_absolute_stop_loss: bool
    absolute_stop_loss_value: float

    use_advanced_bot: bool

    class Config:
        from_attributes = True

class TaskListLightResponse(BaseModel):
    tasks: list[TaskResponseLight]

class UserIdRequest(BaseModel):
    user_id: int

class ChangePasswordRequest(BaseModel):
    old_password: str
    new_password: str

class ResetPasswordRequest(BaseModel):
    user_email: str

class SetResetPasswordRequest(BaseModel):
    token: str
    new_password: str

class MessageToNantucket(BaseModel):
    subject: str
    message: str






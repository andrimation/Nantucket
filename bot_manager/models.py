from sqlalchemy import Column, Integer, String, ForeignKey,Numeric,Float,Boolean
from sqlalchemy.dialects.mysql import DOUBLE
from sqlalchemy.orm import relationship
from pydantic import BaseModel
from decimal import Decimal
from typing import List
from typing import List, Optional
from datetime import datetime

class StartBotReq(BaseModel):
    id: int
    APIKeyPublic: str
    APIKeyPrivate: str

class UpdateReq(BaseModel):
    username: str
    message: str

class TaskPayload(BaseModel):
    id: int
    owner_id: int
    pair: str
    status: str
    task_fail_reason: str
    coin_amount_to_sell: Decimal
    coin_amount_to_buy_in_trade_currency: Decimal
    coin_buy_or_sell_price: Decimal
    current_profit_percentage: float
    price_tick_size: Decimal
    if_one_sell: bool

    # triggerBuyOrSell: bool
    # coolDownStoper: int

    sell_or_buy: str
    minimum_profit_percentage: float
    maximum_buy_negative_percentage: float
    sell_lock_level_step: float
    sell_trigger_minus: float
    sell_start_lock: float
    buy_lock_level_step: float
    buy_trigger_minus: float
    buy_start_lock: float

    use_absolute_stop_loss: bool
    absolute_stop_loss_value: float

    task_auto_delete: Optional[bool]
    task_creation_date: Optional[datetime]
    task_auto_delete_time: Optional[float]

    use_advanced_bot: bool

class TaskList(BaseModel):
    tasks: List[TaskPayload]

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

class TaskUpdateRemoveRequest(BaseModel):
    update: list[TaskPayload]
    remove: list[int]

class UserIdRequest(BaseModel):
    user_id: int


import random

from sqlalchemy.orm import Session
from fastapi import FastAPI, Depends, HTTPException
from .database import Base, engine, get_db
from .models import User,UserPrint,RegisterRequest,CreateTaskReq,Task,BinanceApiKeys,TaskResponse
from .auth_functions import hash_password,verify_password,create_token,decode_token,oauth2_scheme
from .APIKeysFunctions import encrypt
from .APIKeysFunctions import decrypt
import secrets
from datetime import datetime, timedelta,UTC
from sqlalchemy.orm import joinedload

ACTIVATION_TOKEN_TTL_HOURS = 24
FORGOT_PASSWORD_TOKEN_TTL_HOURS = 0.25

## OTRYOWAĆ WSZYSTKO W DB I ZROBIĆ db.rollback() czy jakoś tak w except !!

################ USERS ###################
def create_user(db: Session, username: str, password: str, email: str, phone: str,terms_accepted:bool,terms_accepted_version: str,registered_from_ip:str):
    hashed = hash_password(password)
    user = User(
        username=username,
        password_hash=hashed,
        email=email,
        phone=phone,
        is_active = False,
        activation_token = secrets.token_urlsafe(32),
        activation_token_expires = (datetime.now(UTC) + timedelta(hours=ACTIVATION_TOKEN_TTL_HOURS)),
        terms_accepted = terms_accepted,
        terms_accepted_version = terms_accepted_version,
        terms_accepted_date = datetime.now(UTC),
        registered_from_ip = registered_from_ip
    )
    db.add(user)
    return user

def create_new_user_activation_token(db: Session,user: User):
    user.is_active = False
    user.activation_token = secrets.token_urlsafe(32)
    user.activation_token_expires = (datetime.now(UTC) + timedelta(hours=ACTIVATION_TOKEN_TTL_HOURS))

def activate_user_in_db(db: Session, user: User):
    user.is_active = True
    user.activation_token = None
    user.activation_token_expires = None

def create_user_forgot_password_token(db: Session,user: User):
    try:
        user.forgot_password_token = secrets.token_urlsafe(32)
        user.forgot_password_token_expires = (datetime.now(UTC) + timedelta(hours=FORGOT_PASSWORD_TOKEN_TTL_HOURS))
        db.commit()
        db.refresh(user)
        return True
    except Exception as e:
        db.rollback()
        print("EXCEPTION create_user_forgot_password_token ", e)
        return False

def set_user_new_password(db: Session, user: User, new_Password: str):
    try:
        new_hashed = hash_password(new_Password)
        user.password_hash = new_hashed
        db.add(user)
        return True
    except Exception as e:
        print("EXCEPTION set_user_new_password ",e)
        return False

def delete_user_in_db(db: Session,user: User):
    db.delete(user)

def delete_user_in_db_by_id(db: Session,user_id:int):
    db.query(User).filter(User.id == user_id).delete()

async def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
):
    user_id = decode_token(token)
    user = get_user_by_id(db, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    return user

def get_user_by_id(db: Session, user_id: int):
    return db.query(User).filter(User.id == user_id).first()

def get_user_by_id_with_tasks(db: Session, user_id: int):
    return db.query(User).options(joinedload(User.tasks)).filter(User.id == user_id).first()

def get_user_by_username(db: Session, username: str):
    return db.query(User).filter(User.username == username).first()

def get_user_by_email(db: Session, email: str):
    return db.query(User).filter(User.email == email).first()

def get_user_by_phone(db: Session, phone: str):
    return db.query(User).filter(User.phone == phone).first()

def get_active_users_from_db(db: Session = Depends(get_db)):
    users = (
        db.query(User)
        .filter(
            User.subscription_status == "active",
            User.APIKeyPublic.isnot(None),
            User.APIKeyPublic != "",
            User.APIKeyPrivate.isnot(None),
            User.APIKeyPrivate != "",
        )
        .all()
    )

    for user in users:
        user.APIKeyPublic = decrypt(user.APIKeyPublic)
        user.APIKeyPrivate =  decrypt(user.APIKeyPrivate)

    return users

def save_customer_id_to_db(db: Session, user_id: int, customer_id: str):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    user.stripe_customer_id = customer_id
    db.commit()
    db.refresh(user)
    return {"status": "updated", "user": user.subscription_status}

def set_binance_api_keys_in_db(db:Session,req: BinanceApiKeys, user: User):
    try:
        user.APIKeyPublic = encrypt(req.api_key_public)
        user.APIKeyPrivate = encrypt(req.api_key_private)
        db.commit()
        db.refresh(user)
    except Exception as e:
        db.rollback()
        print("EXCEPTION set_binance_api_keys_in_db: ",e)

################ USERS END ###################

################ TASKS #######################
def create_task_in_db(req: CreateTaskReq, db: Session, user: User):

    task = Task(
        owner_id=user.id,
        pair=req.pair.upper().strip(),
        task_fail_reason=req.task_fail_reason,
        coin_amount_to_sell=req.coin_amount_to_sell,
        coin_amount_to_buy_in_trade_currency=req.coin_amount_to_buy_in_trade_currency,
        coin_buy_or_sell_price=req.coin_buy_or_sell_price,
        current_profit_percentage=req.current_profit_percentage,
        minimum_profit_percentage=req.minimum_profit_percentage,
        maximum_buy_negative_percentage=req.maximum_buy_negative_percentage,
        sell_lock_level_step=req.sell_lock_level_step,
        sell_trigger_minus=req.sell_trigger_minus,
        sell_start_lock=req.sell_start_lock,
        buy_lock_level_step=req.buy_lock_level_step,
        buy_trigger_minus=req.buy_trigger_minus,
        buy_start_lock=req.buy_start_lock,
        sell_or_buy=req.sell_or_buy,
        if_one_sell=req.if_one_sell,
        price_tick_size=req.price_tick_size,
        use_absolute_stop_loss=req.use_absolute_stop_loss,
        absolute_stop_loss_value=req.absolute_stop_loss_value,

        task_auto_delete = user.subscription_type == "Try",
        task_creation_date = datetime.now(UTC),
        # TEST range - dać więcej czasu !
        task_auto_delete_time = random.uniform(3,48),
        use_advanced_bot=req.use_advanced_bot
    )

    db.add(task)
    db.flush()
    db.refresh(task)

    return task

def update_existing_task(inTask: TaskResponse,existingTask: Task, db: Session):
    changed = False

    def set_if_not_none(attr, value):
        nonlocal changed
        if value is not None and getattr(existingTask, attr) != value:
            setattr(existingTask, attr, value)
            changed = True

    set_if_not_none("pair", inTask.pair.upper().strip())
    set_if_not_none("status", inTask.status)
    set_if_not_none("task_fail_reason", inTask.task_fail_reason)
    set_if_not_none("coin_amount_to_sell", inTask.coin_amount_to_sell)
    set_if_not_none("coin_amount_to_buy_in_trade_currency", inTask.coin_amount_to_buy_in_trade_currency)
    set_if_not_none("coin_buy_or_sell_price", inTask.coin_buy_or_sell_price)
    set_if_not_none("current_profit_percentage", inTask.current_profit_percentage)
    set_if_not_none("minimum_profit_percentage", inTask.minimum_profit_percentage)
    set_if_not_none("maximum_buy_negative_percentage", inTask.maximum_buy_negative_percentage)
    set_if_not_none("sell_lock_level_step", inTask.sell_lock_level_step)
    set_if_not_none("sell_trigger_minus", inTask.sell_trigger_minus)
    set_if_not_none("sell_start_lock", inTask.sell_start_lock)
    set_if_not_none("buy_lock_level_step", inTask.buy_lock_level_step)
    set_if_not_none("buy_trigger_minus", inTask.buy_trigger_minus)
    set_if_not_none("buy_start_lock", inTask.buy_start_lock)
    set_if_not_none("sell_or_buy", inTask.sell_or_buy)
    set_if_not_none("if_one_sell", inTask.if_one_sell)
    set_if_not_none("price_tick_size", inTask.price_tick_size)
    set_if_not_none("use_absolute_stop_loss", inTask.use_absolute_stop_loss)
    set_if_not_none("absolute_stop_loss_value", inTask.absolute_stop_loss_value)
    set_if_not_none("use_advanced_bot", inTask.use_advanced_bot)

    if changed:
        db.add(existingTask)
        db.flush()

def get_task_by_id(db: Session, task_id: int, user_id: int):
    task = db.query(Task).filter(Task.id == task_id).first()

    if not task:
        raise HTTPException(status_code=404, detail="Task not found")

    if task.owner_id != user_id:
        raise HTTPException(status_code=403, detail="Not authorized to access this task")

    return task

def get_task_by_id_only(db: Session, task_id: int):
    return db.query(Task).filter(Task.id == task_id).first()

def get_tasks_for_user(db: Session, userId: int):
    tasks = db.query(Task).filter(Task.owner_id == userId).all()
    return tasks

def get_tasks_for_active_users(db: Session):
    tasks = (
        db.query(Task)
        .join(User, Task.owner_id == User.id)
        .filter(User.subscription_status == "active")
        .all()
    )
    return tasks

def change_tasks_from_try_to_normal_subscription(db: Session,user_id:int):
    tasks = get_tasks_for_user(db,user_id)
    for task in tasks:
        task.task_auto_delete = False

def remove_task_from_db(task_id:int,db:Session):
    task = db.query(Task).filter(Task.id == task_id).first()
    if task:
        db.delete(task)

def delete_user_tasks_in_db(db: Session, user_id: int):
    db.query(Task).filter(Task.owner_id == user_id).delete()

def delete_user_and_tasks(db: Session,user_id:int):
    delete_user_tasks_in_db(db, user_id)
    delete_user_in_db_by_id(db, user_id)



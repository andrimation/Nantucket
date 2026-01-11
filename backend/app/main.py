import asyncio
from sqlalchemy.ext.asyncio import AsyncSession
from typing import Dict
from .database import Base, engine, get_db
from sqlalchemy.orm import Session
from sqlalchemy import func,select
from fastapi import Depends,status,FastAPI, HTTPException, Header,Request, APIRouter
import httpx
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from jose import jwt, JWTError
from passlib.context import CryptContext
from pydantic import BaseModel
from fastapi.middleware.cors import CORSMiddleware
from .APIKeysFunctions import check_if_binance_api_key_correct,decrypt
from .auth_functions import hash_password,validate_password_strength
import stripe
from .email_service import send_activation_email,send_reset_password_email
from datetime import datetime, UTC
from fastapi.responses import RedirectResponse
from .auth_functions import create_token,decode_token
from fastapi import BackgroundTasks
from fastapi.concurrency import run_in_threadpool
import os

from .models import (User,
                     UserPrint,
                     RegisterRequest,
                     CreateTaskReq,
                     Task,
                     BinanceApiKeys,
                     TaskResponse,
                     UserResponseWithAPI,
                     TaskListResponse,
                     TaskResponseLight,
                     TaskUpdateRemoveRequest,
                     UserIdRequest,
                     ChangePasswordRequest,
                     ResetPasswordRequest,
                     SetResetPasswordRequest)

from .database_functions import (create_user,
                                 get_user_by_id,
                                 get_user_by_username,
                                 get_user_by_email,
                                 get_user_by_phone,
                                 save_customer_id_to_db,
                                 verify_password,
                                 get_current_user,
                                 create_task_in_db,
                                 set_binance_api_keys_in_db,
                                 get_task_by_id,
                                 get_task_by_id_only,
                                 update_existing_task,
                                 get_tasks_for_user,
                                 get_active_users_from_db,
                                 remove_task_from_db,
                                 get_tasks_for_active_users,
                                 delete_user_tasks_in_db,
                                 delete_user_in_db,
                                 create_new_user_activation_token,
                                 set_user_new_password,
                                 create_user_forgot_password_token,
                                 sync_delete_user_and_tasks_wrapper,
                                 activate_user_in_db
                                 )

# Sprawdzić o co chodzi z tym "CHANGE_THIS"

STRIPE_SECRET_KEY = os.getenv("STRIPE_SECRET_KEY")
STRIPE_WEBHOOK_SECRET = os.getenv("STRIPE_WEBHOOK_SECRET")
INTERNAL_KEY = os.getenv("INTERNAL_KEY")

stripe.api_key = STRIPE_SECRET_KEY

app = FastAPI(title="Bot SaaS Backend")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

#payments router
router = APIRouter()

#Startuje baze danych, z takimi modelami jak są - ale nie będzie później robić migracji bazy itp
# więc baza pozostanie bez zmian.
# @app.on_event("startup")
# def on_startup():
#     # tworzy tabele w bazie, jeśli ich nie ma
#     Base.metadata.create_all(bind=engine)

#Prices Map
PRICE_MAP = {
    "Test": "price_1SlXVD1GMpVmNG8NmGpXpAaR",
    "Lite": "price_1SZFLf1GMpVmNG8NYgpkY3i9",
    "Medium": "price_1SZs6N1GMpVmNG8NRsEUOlWo",
    "Full": "price_1SZs6s1GMpVmNG8N4ghtDMvu",
}
REVERSE_PRICE_MAP = {v: k for k, v in PRICE_MAP.items()}

SUBSCRIPTION_TYPE_TASKS_MAP = {
    "Test": 2,
    "Lite": 3,
    "Medium": 10,
    "Full": 25
}

# MODELE

# API ROUTES
# Main route
@app.get("/")
def root():
    return {"status": "ok"}

# INTERNAL_KEY check function - uzyć tam gdzie np bot_manager requestuje coś od backend albo na odwrót - a nie ma tu weryfikacji usera
def verify_internal_call(x_internal_key: str = Header(None)):
    if x_internal_key != INTERNAL_KEY:
        raise HTTPException(status_code=403, detail="Forbidden")

# LOGIN<USER<AUTH<REGISTER ITP !
def sync_register_user_logic(db: Session, req: RegisterRequest):
    # 1. Sprawdzanie duplikatów wewnątrz jednego bloku sync
    if get_user_by_username(db, req.username):
        raise HTTPException(400, "Username already used")
    if get_user_by_email(db, req.email):
        raise HTTPException(400, "Email already used")
    if get_user_by_phone(db, req.phone):
        raise HTTPException(400, "Phone already used")

    try:
        user = create_user(db, req.username, req.password, req.email, req.phone)
        db.commit()
        db.refresh(user)
        return user
    except Exception as e:
        db.rollback()
        raise e

@app.post("/register")
async def register(req: RegisterRequest, background_tasks: BackgroundTasks,db: Session = Depends(get_db)):
    if not validate_password_strength(req.password):
        raise HTTPException(400, "Password is too weak")

    try:
        user = await run_in_threadpool(sync_register_user_logic, db, req)
        background_tasks.add_task(send_activation_email,user.email, user.activation_token)
        return {"status": "registered"}
    except HTTPException as he:
        raise he  # Przekazujemy znane błędy (np. 400 Bad Request)
    except Exception:
        return {"status": "Something went wrong."}

@app.post("/login")
async def login(
    background_tasks: BackgroundTasks,
    form: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db),
):
    username = form.username
    password = form.password

    user = await run_in_threadpool(get_user_by_username,db, username)
    if not user:
        raise HTTPException(status_code=400, detail="Invalid credentials")

    if not verify_password(password, user.password_hash):
        raise HTTPException(status_code=400, detail="Invalid credentials")

    if not user.is_active and username != "andrik":
        if user.activation_token_expires < datetime.now(UTC):
            await run_in_threadpool(create_new_user_activation_token,db,user)
            background_tasks.add_task(send_activation_email,user.email, user.activation_token)
            raise HTTPException(status_code=400, detail="Your account is not activated and your activation link has expired! We send you new activation link. Please check your email and click latest activation link.")

        else:
            raise HTTPException(status_code=400, detail="Your account is not activated! Please check your email for activation link. If you haven’t received it, please contact us — we’ll respond shortly.")

    token = create_token(user.id)
    return {"access_token": token, "token_type": "bearer"}

@app.get("/activate")
async def activate_account(token: str,background_tasks: BackgroundTasks, ,db: Session = Depends(get_db)):
    user = db.query(User).filter(User.activation_token == token).first()

    if not user:
        raise HTTPException(400, "Invalid token")

    if user.activation_token_expires < datetime.now(UTC):
        await run_in_threadpool(create_new_user_activation_token,db,user)
        background_tasks.add_task(send_activation_email,user.email, user.activation_token)
        raise HTTPException(400, "Activation link expired. New activation link send. Please check your email")

    await run_in_threadpool(activate_user_in_db,db,user)

    return RedirectResponse(
        url="https://nantucket.com.pl/activated",
        status_code=302
    )

@app.get("/get_current_user_subscription_status")
def get_current_user_subscription_status(user: User = Depends(get_current_user)):
    status = user.subscription_status
    return {"status":status}

@app.get("/get_current_user_api_keys_status")
def get_current_user_api_keys_status(user: User = Depends(get_current_user)):
    decrypted_api_public = decrypt(user.APIKeyPublic)
    decrypted_api_private = decrypt(user.APIKeyPrivate)
    if decrypted_api_public == "" or decrypted_api_private == "":
        return {"status":"not_ok"}
    else:
        return {"status": "ok"}

### Używamy gdy bot_manager padnie i musimy wystartować workerów dla wszystkich aktywnych userów
@app.get("/get_active_users", response_model=list[UserResponseWithAPI])
def get_all_active_users(db: Session = Depends(get_db),_=Depends(verify_internal_call)):
    active_users = get_active_users_from_db(db)
    return active_users

@app.post("/provide_binance_api_keys")
async def provide_binance_api_keys(req: BinanceApiKeys, user=Depends(get_current_user),db: Session = Depends(get_db)):
    keys_correct = await check_if_binance_api_key_correct(req.api_key_public,req.api_key_private)
    if keys_correct:
        await run_in_threadpool(set_binance_api_keys_in_db,db,req,user)
        return {"status": "updated"}
    else:
        return {"status": "wrong_keys"}


# Logout powinien odbywać sie za pośrednictwem frontendu - !! tzn frontent usuwa posiadany Token
# w backendzie nic się nie zmienia - po prostu frontend nie mając już tokena nie może nic zrobić.

async def delete_user(user, db):
    await stop_bot_for_current_user(user)
    await delete_bot_for_user(user.id)

    await run_in_threadpool(sync_delete_user_and_tasks_wrapper,db,user)


@app.post("/set_new_password")
def set_new_password(req: ChangePasswordRequest,db: Session = Depends(get_db), user: User = Depends(get_current_user)):

    old_password = req.old_password
    new_password = req.new_password

    if not verify_password(old_password, user.password_hash):
        raise HTTPException(status_code=400, detail="Invalid credentials!")

    if new_password == old_password:
        raise HTTPException(status_code=400, detail="Failed to set new password! New password is the same as old!")

    if not validate_password_strength(new_password):
        raise HTTPException(
            status_code=400,
            detail="Password must be at least 8 characters long and contain an uppercase letter, a digit, and a special character",
        )

    if set_user_new_password(db,user,new_password):
        db.commit()
        db.refresh(user)
        return {"status":"New password set."}
    else:
        db.rollback()
        raise HTTPException(status_code=500, detail="Failed to set new password!")

@app.post("/send_reset_password_link")
async def send_reset_password_link(req: ResetPasswordRequest,background_tasks: BackgroundTasks,db: Session = Depends(get_db)):
    user_email = req.user_email
    user = get_user_by_email(db,user_email)

    if user is None:
        raise HTTPException(status_code=400, detail="Failed to send link!")

    else:
        linkCreated = await run_in_threadpool(create_user_forgot_password_token,db,user)
        if linkCreated:
            background_tasks.add_task(send_reset_password_email,user.email,user.forgot_password_token)
            return {"status":"Password reset link sent. Please check the email address you used to register your account."}
        else:
            return {"status":"Something went wrong.. Please try again later."}

@app.post("/reset_set_new_password")
def reset_set_new_password(req: SetResetPasswordRequest, db: Session = Depends(get_db)):
    now = datetime.now(UTC)

    user = db.query(User).filter(
        User.forgot_password_token == req.token
    ).first()

    if (
        not user
        or user.forgot_password_token_expires is None
        or user.forgot_password_token_expires < now
    ):
        raise HTTPException(400, "Invalid or expired reset link")

    if not validate_password_strength(req.new_password):
        raise HTTPException(400, "Password must be at least 8 characters long and contain an uppercase letter, a digit, and a special character")

    if set_user_new_password(db, user, req.new_password):
        user.forgot_password_token = None
        user.forgot_password_token_expires = None
        db.commit()
        return {"status": "Password successfully changed"}
    else:
        db.rollback()
        return {"status": "Something went wrong. Please try again later"}


##### BOT #####

@app.post("/start_bot_for_current_user")
async def start_bot_for_current_user(user=Depends(get_current_user)):

    if user.subscription_status != "active":
        raise HTTPException(status_code=400, detail="Subscription is not active!")

    if not user.APIKeyPublic or not user.APIKeyPrivate:
        raise HTTPException(
            status_code=400,
            detail="Provide API keys"
        )

    decrypted_api_public = decrypt(user.APIKeyPublic)
    decrypted_api_private = decrypt(user.APIKeyPrivate)

    if decrypted_api_private is not "" and decrypted_api_public is not "":
        async with httpx.AsyncClient(timeout=3.0) as client:
            try:
                await client.post("http://bot_manager:9001/start_worker_for_user", json={
                    "id": user.id,
                    "APIKeyPublic": decrypted_api_public,
                    "APIKeyPrivate": decrypted_api_private},
                    headers={
                          "X-Internal-Key": INTERNAL_KEY
                    }
                                  )
                return {"status": True}
            except httpx.RequestError as e:
                print("Bot manager offline:", e)
                return {"status": False}

    return {"status": False}

@app.post("/stop_bot_for_current_user")
async def stop_bot_for_current_user(user=Depends(get_current_user)):
    await stop_bot_for_user(user.id)

async def stop_bot_for_user_by_id(user_id: int):
    await stop_bot_for_user(user_id)

async def stop_bot_for_user(user_id:int):
    async with httpx.AsyncClient(timeout=3.0) as client:
        try:
            await client.post(f"http://bot_manager:9001/stop_worker/{user_id}",
                              headers={
                                  "X-Internal-Key": INTERNAL_KEY
                              }
                            )
            return {"status": False}

        except httpx.RequestError as e:
            print("Bot manager offline:", e)
            return {"status": False}

async def delete_bot_for_user(user_id:int):
    async with httpx.AsyncClient(timeout=3.0) as client:
        try:
            resp = await client.post(f"http://bot_manager:9001/delete_worker",
                              json={"user_id": user_id},
                              headers={
                                  "X-Internal-Key": INTERNAL_KEY
                              }
                            )
            resp.raise_for_status()
            return resp.json()

        except httpx.RequestError as e:
            print("Bot manager offline:", e)
            return {"status": False}

@app.get("/get_current_user_bot_status")
async def get_current_user_bot_status(user=Depends(get_current_user)):
    async with httpx.AsyncClient(timeout=3.0) as client:
        try:
            resp = await client.get(
                f"http://bot_manager:9001/get_user_bot_status/{user.id}",
                headers={
                    "X-Internal-Key": INTERNAL_KEY
                }
            )
            return resp.json()

        except httpx.RequestError:
            return {"status": False}

################################################# TASKS #################################################
@app.post("/validate_task_pair")
async def validate_task_pair(req: Request,user=Depends(get_current_user)):
    async with httpx.AsyncClient(timeout=3.0) as client:
        try:
            answer = await client.post(f"http://bot_manager:9001/check_if_pair_valid",
                              json= await req.json(),
                              headers={
                                  "X-Internal-Key": INTERNAL_KEY
                              }
                              )
            return answer.json()
        except httpx.RequestError:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="bot_manager unavailable"
            )

def Check_if_add_task_possible(db: Session,user: User):
    if user.subscription_type == "Master":
        return True
    print(user.subscription_type)
    max_tasks = SUBSCRIPTION_TYPE_TASKS_MAP[user.subscription_type]
    current_tasks = (
        db.query(func.count(Task.id))
        .filter(
            Task.owner_id == user.id,
        )
        .scalar()
    )

    return current_tasks < max_tasks

@app.get("/Check_if_add_task_possible_from_browser")
def Check_if_add_task_possible_from_browser(db:Session=Depends(get_db),user=Depends(get_current_user)):
    if Check_if_add_task_possible(db,user):
        return {"status":True}
    else:
        return {"status":False}


# 1. Łączymy logikę DB w jedną bezpieczną transakcję
def sync_add_task_process(db: Session, user: User, req: CreateTaskReq):
    if not Check_if_add_task_possible(db, user):
        return None  # Limit przekroczony

    task = create_task_in_db(req, db, user)
    db.commit()
    db.refresh(task)
    return task


@app.post("/create_task")
async def create_task(req: CreateTaskReq, db: Session = Depends(get_db), user=Depends(get_current_user)):
    try:
        task = await run_in_threadpool(sync_add_task_process, db, user, req)

        if not task:
            return {"status": False, "detail": "Task limit reached"}

        task_data = TaskResponse.model_validate(task).model_dump(mode="json")
        task_response = {"tasks": [task_data]}

    except Exception as e:
        print(f"EXCEPTION create_task: {e}")
        return {"status": False, "detail": "Database error"}

    async with httpx.AsyncClient(timeout=3.0) as client:
        try:
            response = await client.post(
                f"http://bot_manager:9001/create_tasks",
                json=task_response,
                headers={"X-Internal-Key": INTERNAL_KEY}
            )
            response.raise_for_status()
            return {"status": True}

        except (httpx.RequestError, httpx.HTTPStatusError) as e:
            print(f"EXCEPTION create_task: {e}")
            return {"status": False, "detail": "Something went wrong.."}


######################################################################################
#   W tej funkcji jest tak, to co chcemy updejtnąć w DB wysyłamy w {"update" : list  #
#   to co chcemy usunąć wysyłamy w {"remove":list                                    #
######################################################################################
@app.post("/update_tasks_in_db_from_browser")
async def update_tasks_in_db_from_browser(inTasks: TaskUpdateRemoveRequest,background_tasks: BackgroundTasks, db: Session = Depends(get_db), user = Depends(get_current_user)):
    await update_tasks_in_db(inTasks,background_tasks,db,user)

@app.post("/update_tasks_in_db_from_bot_manager")
async def update_tasks_in_db_from_bot_manager(inTasks: TaskUpdateRemoveRequest,background_tasks: BackgroundTasks, db: Session = Depends(get_db), user = None,_=Depends(verify_internal_call)):
    await update_tasks_in_db(inTasks,background_tasks,db, user)

async def update_tasks_in_db(inTasks: TaskUpdateRemoveRequest,background_tasks: BackgroundTasks,db,user = None):
    print("in tasks: ", inTasks)
    try:
        tasksToExecute = inTasks.execute

        tasksToExecuteInBot = []

        ## Remove,Create,Update ##
        tasksToRemoveInBot,tasksToCreateInBot,tasksToUpdateInBot = await run_in_threadpool(update_tasks_db_sync,inTasks,user,db)

        #### EXECUTE TASKS ####
        if tasksToExecute and user is not None:
            for task in tasksToExecute:
                tasksToExecuteInBot.append({"owner_id":user.id,"task_id":task})

        background_tasks.add_task(send_manager_tasks_to_remove_and_update,tasksToRemoveInBot,tasksToCreateInBot,tasksToUpdateInBot,tasksToExecuteInBot)

    except Exception as e:
        print(e)

def update_tasks_db_sync(inTasks, user, db):
    try:
        removed = remove_tasks_sync(inTasks.remove, db)
        created = create_tasks_sync(user, db, inTasks.create)
        updated = update_tasks_sync(db, inTasks.update)
        db.commit()
        return removed, created, updated
    except Exception as e:
        db.rollback()  # Wszystkie zmiany z pkt 1 zostaną cofnięte
        print(f"Błąd transakcji: {e}")
        raise e

def remove_tasks_sync(tasksToRemove,db:Session):
    tasksToRemoveInBot = []
    if tasksToRemove:
        for task_id in tasksToRemove:
            db_task = get_task_by_id_only(db, task_id)
            if db_task is not None:
                tasksToRemoveInBot.append({"owner_id": db_task.owner_id, "task_id": db_task.id})

        delete_tasks(tasksToRemove, db)
    return  tasksToRemoveInBot

def create_tasks_sync(user: User,db:Session,tasksToCreate):
    tasksToCreateInBot = []
    if user is not None:
        if Check_if_add_task_possible(db, user):
            if tasksToCreate:
                for task_to_create in tasksToCreate:
                    task = create_task_in_db(task_to_create, db, user)
                    tasksToCreateInBot.append(TaskResponse.model_validate(task).model_dump(mode="json"))
    return tasksToCreateInBot

def update_tasks_sync(db:Session,tasksToUpdate):
    tasksToUpdateInBot = []
    for task in tasksToUpdate:
        taskInDb = get_task_by_id_only(db, task.id)
        if taskInDb:
            update_existing_task(task, taskInDb, db)
            tasksToUpdateInBot.append(TaskResponse.model_validate(task).model_dump(mode="json"))
    return tasksToUpdateInBot

async def send_manager_tasks_to_remove_and_update(tasksToRemoveInBot = None,tasksToCreateInBot = None,tasksToUpdateInBot = None,tasksToExecuteInBot = None):
    try:
        async with httpx.AsyncClient() as client:
            await client.post(
                f"http://bot_manager:9001/create_remove_and_update_tasks",
                json={"create":tasksToCreateInBot,"remove": tasksToRemoveInBot,"update":tasksToUpdateInBot,"execute":tasksToExecuteInBot},
                headers={
                    "X-Internal-Key": INTERNAL_KEY
                },
                timeout=3.0
            )
    except Exception as e:
        print(e)

@app.get("/get_task_by_id/{task_id}", response_model=TaskResponse)
def get_task(task_id: int, db: Session = Depends(get_db), user=Depends(get_current_user)):
    task = get_task_by_id(db, task_id, user)
    return task

@app.get("/get_user_tasks", response_model=list[TaskResponse])
def get_user_tasks(db: Session = Depends(get_db), user=Depends(get_current_user)):
    tasks = get_tasks_for_user(db, user.id)
    return tasks

@app.get("/get_user_tasks_light", response_model=list[TaskResponseLight])
async def get_user_tasks_light(db: Session = Depends(get_db), user=Depends(get_current_user)):
    tasks = []
    try:
        async with httpx.AsyncClient() as client:
            tasks = await client.get(
                f"http://bot_manager:9001/get_ui_tasks_info/{user.id}",
                headers={
                    "X-Internal-Key": INTERNAL_KEY
                },
                timeout=3.0
            )
            # print("resp,",tasks.json())
            return tasks.json()
    except Exception as e:
        print(e)
    return tasks

@app.get("/all_bots_start_tasks_request", response_model=TaskListResponse)
def all_bots_start_tasks_request(db: Session = Depends(get_db),_=Depends(verify_internal_call)):
    tasks = get_tasks_for_active_users(db)
    return {"tasks":tasks}

def delete_tasks(task_ids: list[int], db: Session):
    try:
        for task_id in task_ids:
            remove_task_from_db(task_id, db)
    except Exception:
        raise

# Payments router
@router.post("/payment/create-checkout-session")
async def create_checkout_session(plan: str,user=Depends(get_current_user),db=Depends(get_db)):

    # print(plan)

    # jeśli nie masz customer_id, tworzysz pierwsze:
    if not user.stripe_customer_id:
        customer = stripe.Customer.create(email=user.email)
        save_customer_id_to_db(db,user.id, customer.id)
    else:
        customer = stripe.Customer.retrieve(user.stripe_customer_id)

    price_id = PRICE_MAP.get(plan)

    session = stripe.checkout.Session.create(
        mode="subscription",
        customer=customer.id,
        client_reference_id=user.id,   # powiązanie z Twoją bazą

        line_items=[
            {"price": price_id, "quantity": 1}
        ],

        success_url="https://twoja-domena/success",
        cancel_url="https://twoja-domena/cancel",
    )

    return {"url": session.url}

@router.delete("/delete_user_account")
async def delete_user_account(
    user=Depends(get_current_user),
    db: Session = Depends(get_db)
):
    # Tu poniżej też sprawdzać czy subskrypcja nie kończy się już określonego dnia !! bo jeśli tak, to wywala
    # błąd - bo stripe już kończy tę subskrypcję kiedyś
    # 1. anuluj subskrypcję w Stripe
    try:
        if user.subscription_id:
            cancel_user_subscription_now(user)

        await delete_user(user,db)

        return {"status": "deleted"}
    except:
        return {"status": "unclear"}

@router.delete("/user_stop_subscription_at_period_end")
async def user_stop_subscription_at_period_end(
    user=Depends(get_current_user),
    db: Session = Depends(get_db)
):
    cancel_subscription_at_period_end(user)

    return {"status": "ok"}

def cancel_user_subscription_now(user: User):
    if not user.subscription_id:
        return None

    # natychmiastowe anulowanie
    try:
        return stripe.Subscription.delete(
            user.subscription_id
        )
    except Exception as e:
        print("cancel_user_subscription_now ",e)

def cancel_subscription_at_period_end(user: User):
    sub_id = user.subscription_id
    # Sprawdzić czy subskrypcja kończy się określonego dnia
    if not sub_id or not isinstance(sub_id, str):
        raise HTTPException(
            status_code=400,
            detail="User has no active Stripe subscription"
        )
    stripe.Subscription.modify(
        sub_id,
        cancel_at_period_end=True
    )

@router.post("/stripe/webhook")
async def stripe_webhook(request: Request, db: Session = Depends(get_db)):
    payload = await request.body()
    sig = request.headers.get("stripe-signature")

    try:
        event = stripe.Webhook.construct_event(
            payload, sig, STRIPE_WEBHOOK_SECRET
        )
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

    event_type = event["type"]
    data = event["data"]["object"]

    # ----------------------------------------------------------
    # 0. Info: przygotowanie mapy price_id -> plan
    # ----------------------------------------------------------

    # ----------------------------------------------------------
    # 1. checkout.session.completed → pierwsza płatność
    #    TU ZAWSZE USTAWIAMY customer_id / subscription_id
    # ----------------------------------------------------------
    if event_type == "checkout.session.completed":
        customer_id = data.get("customer")
        subscription_id = data.get("subscription")
        user_id = data.get("client_reference_id")

        user = db.query(User).filter(User.id == user_id).first()

        if user:
            user.stripe_customer_id = customer_id
            user.subscription_id = subscription_id
            user.subscription_status = "active"
            db.commit()

            # jeśli user nie miał bota - a ma podane dane API keys to startujemy bota

        return {"status": "checkout.session.completed processed"}

    # ----------------------------------------------------------
    # 2. invoice.paid → kolejny miesiąc opłacony
    # ----------------------------------------------------------
    if event_type == "invoice.paid":
        customer_id = data.get("customer")
        user = db.query(User).filter(User.stripe_customer_id == customer_id).first()

        if user:
            user.subscription_status = "active"
            db.commit()

            # jeśli user miał zawieszonego bota - a ma podane dane API keys to startujemy bota

        return {"status": "invoice.paid processed"}


    # ----------------------------------------------------------
    # 3. invoice.payment_failed → pierwsza nieudana próba
    # ----------------------------------------------------------
    if event_type == "invoice.payment_failed":
        customer_id = data.get("customer")
        user = db.query(User).filter(User.stripe_customer_id == customer_id).first()

        if user:
            user.subscription_status = "past_due"  # Stripe będzie próbował ponownie
            db.commit()

        return {"status": "invoice.payment_failed processed"}


    # ----------------------------------------------------------
    # 4. customer.subscription.created / updated
    #    → zawsze ma items → price_id → typ subskrypcji
    # ----------------------------------------------------------
    if event_type in ("customer.subscription.created", "customer.subscription.updated"):
        customer_id = data.get("customer")
        status = data.get("status")  # active/past_due/unpaid/canceled
        price_id = data["items"]["data"][0]["price"]["id"]
        subscription_type = REVERSE_PRICE_MAP.get(price_id)

        user = db.query(User).filter(User.stripe_customer_id == customer_id).first()

        # Uwaga: user może nie istnieć, jeśli created przyszło wcześniej niż checkout.session.completed
        if not user:
            return {"status": f"{event_type} but user not found"}

        # ustawiamy typ planu
        if subscription_type:
            user.subscription_type = subscription_type

        # ustawiamy status subskrypcji (tylko updated)
        if event_type == "customer.subscription.updated":
            if status == "active":
                user.subscription_status = "active"
            elif status == "past_due":
                user.subscription_status = "past_due"
            elif status in ["unpaid", "canceled"]:
                user.subscription_status = "inactive"
                #tu robimy stop bota dla usera
                await stop_bot_for_user_by_id(user.id)

        db.commit()
        return {"status": f"{event_type} processed"}

    if event_type == "customer.subscription.deleted":
        customer_id = data.get("customer")
        user = db.query(User).filter(User.stripe_customer_id == customer_id).first()

        if user:
            user.subscription_status = "inactive"
            db.commit()
            await stop_bot_for_user_by_id(user.id)


    # ----------------------------------------------------------
    # 5. Ignorujemy resztę
    # ----------------------------------------------------------
    return {"status": f"ignored event {event_type}"}



# Router musi być na samym dole -> po zdefiniuwaniu wszysktich ścieżek
app.include_router(router)

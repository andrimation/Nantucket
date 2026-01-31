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
from .auth_functions import hash_password,validate_password_strength,get_current_user_id_from_jwt
import stripe
from .email_service import send_activation_email,send_reset_password_email,send_email_to_nantucket
from datetime import datetime, UTC
from fastapi.responses import RedirectResponse
from .auth_functions import create_token,decode_token
from fastapi import BackgroundTasks,Request
from fastapi.concurrency import run_in_threadpool
from .http_client import http_get,http_post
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
                     SetResetPasswordRequest,
                     MessageToNantucket)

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
                                 delete_user_and_tasks,
                                 activate_user_in_db,
                                 change_tasks_from_try_to_normal_subscription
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
    "Mini": "price_1SqWLe1GMpVmNG8NSkaMCtNc",
    "Lite": "price_1SZFLf1GMpVmNG8NYgpkY3i9",
    "Medium": "price_1SZs6N1GMpVmNG8NRsEUOlWo",
    "Full": "price_1SZs6s1GMpVmNG8N4ghtDMvu",
}
REVERSE_PRICE_MAP = {v: k for k, v in PRICE_MAP.items()}

SUBSCRIPTION_TYPE_TASKS_MAP = {
    "Try": 3,
    "Lite": 5,
    "Medium": 15,
    "Full": 30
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

def get_client_ip(request: Request) -> str:
    x_forwarded_for = request.headers.get("x-forwarded-for")
    if x_forwarded_for:
        return x_forwarded_for.split(",")[0].strip()
    x_real_ip = request.headers.get("x-real-ip")
    if x_real_ip:
        return x_real_ip
    if request.client:
        return request.client.host

    return "unknown"

# LOGIN<USER<AUTH<REGISTER ITP !
def sync_register_user_logic(db: Session, req: RegisterRequest, request:Request):
    # 1. Sprawdzanie duplikatów wewnątrz jednego bloku sync
    try:
        if get_user_by_username(db, req.username):
            raise HTTPException(400, "Username already used")
        if get_user_by_email(db, req.email):
            raise HTTPException(400, "Email already used")
        if get_user_by_phone(db, req.phone):
            raise HTTPException(400, "Phone already used")
        if not req.terms_accepted:
            raise HTTPException(422, "Terms must be accepted")
        user_ip = get_client_ip(request)
        user = create_user(db, req.username, req.password, req.email, req.phone,req.terms_accepted,req.terms_accepted_version,user_ip)

        db.commit()
        db.refresh(user)
        return user
    except Exception as e:
        db.rollback()
        print(" NANTUCKET_LOG: backend: sync_register_user_logic: ", e)
        raise


@app.post("/register")
def register(req: RegisterRequest,request:Request,background_tasks: BackgroundTasks,db: Session = Depends(get_db)):
    try:
        if not validate_password_strength(req.password):
            raise HTTPException(400, "Password is too weak")

        user = sync_register_user_logic(db,req,request)
        background_tasks.add_task(send_activation_email,user.email, user.activation_token)
        background_tasks.add_task(send_email_to_nantucket,"a-osiecki@o2.pl",user.email,"Nowe konto !!",f"Mamy nowego usera o nazwie {user.username}!!")

        return {"status": "registered"}
    except HTTPException as he:
        print("NANTUCKET: backend: register: ",he)
        raise he  # Przekazujemy znane błędy (np. 400 Bad Request)
    except Exception:
        return {"status": "Something went wrong. Failed to register :("}

@app.post("/login")
async def login(
    background_tasks: BackgroundTasks,
    form: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db),
):
    try:
        username = form.username
        password = form.password
    except Exception as e:
        print(" NANTUCKET_LOG: backend: login: - exception 1", e)
        raise HTTPException(500, "Something went wrong")
    try:
        user = await run_in_threadpool(get_user_by_username,db,username)
        if not user:
            await asyncio.sleep(0.7)
            print(" NANTUCKET_LOG: Invalid credentials")
            raise HTTPException(401, "Invalid credentials")

        validPassword = await run_in_threadpool(verify_password,password,user.password_hash)
        if not validPassword:
            await asyncio.sleep(0.7)
            print(" NANTUCKET_LOG: Invalid credentials")
            raise HTTPException(401, "Invalid credentials")

        if not user.is_active and username != "andrik":
            if user.activation_token_expires < datetime.now(UTC):
                create_new_user_activation_token(db, user)
                background_tasks.add_task(send_activation_email, user.email, user.activation_token)
                raise HTTPException(403, "Activation expired, new link sent")
            else:
                raise HTTPException(403, "Account not activated")
    except HTTPException as e:
        print(" NANTUCKET_LOG: backend: login: ",e)
        raise e
    try:
        allowed_tasks = SUBSCRIPTION_TYPE_TASKS_MAP.get(user.subscription_type, 0)
        token = create_token(user.id,user.email,user.subscription_status,user.subscription_type,allowed_tasks)
        return {"access_token": token, "token_type": "bearer"}
    except Exception as e:
        print(" NANTUCKET_LOG: backend: login: tworzenie tokena i cos z allowed tasks - tam szukaj",e)
        raise HTTPException(500, "Failed to login")

@app.get("/activate")
def activate_account(token: str,background_tasks: BackgroundTasks,db: Session = Depends(get_db)):
    try:
        user = db.query(User).filter(User.activation_token == token).first()
        if not user:
            raise HTTPException(400, "Invalid token")

        if user.activation_token_expires < datetime.now(UTC):
            create_new_user_activation_token(db,user)
            background_tasks.add_task(send_activation_email,user.email, user.activation_token)
            raise HTTPException(400, "Activation link expired. New activation link send. Please check your email")
    except HTTPException as e:
        print(" NANTUCKET_LOG: backend: login: ", e)
        raise e
    try:
        activate_user_in_db(db,user)
        db.commit()

        return RedirectResponse(
            url="https://nantucket.com.pl/activated",
            status_code=302
        )
    except Exception as e:
        print(" NANTUCKET_LOG: backend: activate_account: ",e)
        db.rollback()
        raise HTTPException(500, "Failed to activate account")

@app.get("/get_current_user_subscription_status")
def get_current_user_subscription_status(user = Depends(get_current_user_id_from_jwt)):
    try:
        status = user["subscriptionStatus"]
        return {"status":status}
    except Exception as e:
        print(" NANTUCKET_LOG: backend: get_current_user_subscription_status: ",e)
        raise HTTPException(500, "Failed to get subscription status")

@app.get("/get_current_user_subscription_type")
def get_current_user_subscription_type(user = Depends(get_current_user_id_from_jwt)):
    try:
        subscription_type = user["subscriptionOption"]
        return {"type":subscription_type}
    except Exception as e:
        print(" NANTUCKET_LOG: backend: get_current_user_subscription_type: ",e)
        raise HTTPException(500, "Failed to get subscription type")

@app.get("/get_current_user_api_keys_status")
def get_current_user_api_keys_status(user: User = Depends(get_current_user)):
    try:
        decrypted_api_public = decrypt(user.APIKeyPublic)
        decrypted_api_private = decrypt(user.APIKeyPrivate)
        if decrypted_api_public == "" or decrypted_api_private == "":
            return {"status":"not_ok"}
        else:
            return {"status": "ok"}
    except Exception as e:
        print(" NANTUCKET_LOG: backend: get_current_user_api_keys_status: ",e)
        raise HTTPException(500, "Failed to get api keys")

### Używamy gdy bot_manager padnie i musimy wystartować workerów dla wszystkich aktywnych userów
@app.get("/get_active_users", response_model=list[UserResponseWithAPI])
def get_all_active_users(db: Session = Depends(get_db),_=Depends(verify_internal_call)):
    try:
        active_users = get_active_users_from_db(db)
        return active_users
    except Exception as e:
        print(" NANTUCKET_LOG: backend: get_all_active_users: ",e)

@app.post("/provide_binance_api_keys")
async def provide_binance_api_keys(req: BinanceApiKeys, user=Depends(get_current_user),db: Session = Depends(get_db)):
    try:
        keys_correct = await check_if_binance_api_key_correct(req.api_key_public,req.api_key_private)
        if keys_correct:
            await run_in_threadpool(set_binance_api_keys_in_db,db,req,user)
            return {"status": "updated"}
        else:
            return {"status": "wrong_keys"}
    except Exception as e:
        print(" NANTUCKET_LOG: backend: get_all_active_users: ",e)
        raise HTTPException(500, "Failed to update API keys")

# Logout powinien odbywać sie za pośrednictwem frontendu - !! tzn frontent usuwa posiadany Token
# w backendzie nic się nie zmienia - po prostu frontend nie mając już tokena nie może nic zrobić.

@app.post("/set_new_password")
def set_new_password(req: ChangePasswordRequest,db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    try:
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
    except HTTPException as he:
        print(" NANTUCKET_LOG: backend: set_new_password: ", he)
        raise he  #
    except Exception as e:
        db.rollback()
        print(" NANTUCKET_LOG: backend: set_new_password: ", e)
        raise HTTPException(500, "Failed to change password")

@app.post("/send_reset_password_link")
def send_reset_password_link(req: ResetPasswordRequest,background_tasks: BackgroundTasks,db: Session = Depends(get_db)):
    try:
        user_email = req.user_email
        user = get_user_by_email(db,user_email)

        if user is None:
            raise HTTPException(status_code=400, detail="Failed to send link!")

        else:
            linkCreated = create_user_forgot_password_token(db,user)
            if linkCreated:
                background_tasks.add_task(send_reset_password_email,user.email,user.forgot_password_token)
                return {"status":"Password reset link sent. Please check the email address you used to register your account."}
            else:
                return {"status":"Something went wrong.. Please try again later."}

    except HTTPException as he:
        print(" NANTUCKET_LOG: backend: send_reset_password_link: ", he)
        raise he  #
    except Exception as e:
        print(" NANTUCKET_LOG: backend: send_reset_password_link: ", e)
        raise HTTPException(500, "Failed to create password reset link.")


@app.post("/reset_set_new_password")
def reset_set_new_password(req: SetResetPasswordRequest, db: Session = Depends(get_db)):
    try:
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
            print(" NANTUCKET_LOG: user new password set")
            return {"status": "Password successfully changed"}
        else:
            db.rollback()
            raise HTTPException(400, "Something went wrong. Please try again later..")
    except HTTPException as he:
        print(" NANTUCKET_LOG: backend: reset_set_new_password: ", he)
        raise he
    except Exception as e:
        db.rollback()
        print(" NANTUCKET_LOG: backend: reset_set_new_password: ", e)
        raise HTTPException(500, "Failed to set new password.")


@app.delete("/delete_user_account")
async def delete_user_account(
    user=Depends(get_current_user),
    db: Session = Depends(get_db)
):
    try:
        user_id = user.id
        if user.subscription_id:
            await run_in_threadpool(cancel_user_subscription_now, user)
        await stop_and_delete_bot(user_id)
        await run_in_threadpool(delete_user_and_tasks,db,user_id)

        db.commit()
        return {"status": "deleted"}
    except Exception as e:
        db.rollback()
        print(" NANTUCKET_LOG: backend: delete_user_account: ", e)
        raise HTTPException(500, "Failed to delete user.")

@app.post("/sent_message_to_nantucket")
async def send_message_to_nantucket(req: MessageToNantucket,background_tasks: BackgroundTasks,user = Depends(get_current_user_id_from_jwt)):
    try:
        if user["subscriptionOption"] in ["Lite","Medium","Full"]:
            sender_email = user["email"]
            background_tasks.add_task(send_email_to_nantucket,"a-osiecki@o2.pl",sender_email,req.subject,req.message)
            return {"status": "ok"}
        else:
            return {"status": "Try subscription"}
    except Exception as e:
        print(" NANTUCKET_LOG: backend: send_message_to_nantucket: ", e)
        raise HTTPException(500, "Could not send message.")

##### BOT #####

@app.post("/start_bot_for_current_user")
async def start_bot_for_current_user(user: User=Depends(get_current_user)):
    try:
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
            try:
                await http_post("http://bot_manager:9001/start_worker_for_user", json={
                    "id": user.id,
                    "APIKeyPublic": decrypted_api_public,
                    "APIKeyPrivate": decrypted_api_private},
                    headers={
                          "X-Internal-Key": INTERNAL_KEY
                    }
                                  )
                return {"status": True}
            except httpx.RequestError as e:
                print(" NANTUCKET_LOG: Bot manager offline:", e)
                return {"status": False}

        return {"status": False}

    except HTTPException as he:
        print(" NANTUCKET_LOG: backend: start_bot_for_current_user: ", he)
        raise he
    except Exception as e:
        print(" NANTUCKET_LOG: backend: start_bot_for_current_user: ", e)
        raise HTTPException(500, "Failed to start bot.")

@app.post("/stop_bot_for_current_user")
async def stop_bot_for_current_user(user=Depends(get_current_user)):
    try:
        await stop_bot_for_user(user.id)
    except Exception as e:
        print(" NANTUCKET_LOG: backend: stop_bot_for_current_user: ", e)
        raise HTTPException(500, "Failed to stop bot.")

async def stop_bot_for_user_by_id(user_id: int):
    await stop_bot_for_user(user_id)

async def stop_bot_for_user(user_id:int):
    try:
        await http_post(f"http://bot_manager:9001/stop_worker/{user_id}",
                          headers={
                              "X-Internal-Key": INTERNAL_KEY
                          }
                        )
        return {"status": False}

    except httpx.RequestError as e:
        print(" NANTUCKET_LOG: Bot manager offline:", e)
        return {"status": False}

async def delete_bot_for_user(user_id:int):
    try:
        resp = await http_post(f"http://bot_manager:9001/delete_worker",
                          json={"user_id": user_id},
                          headers={
                              "X-Internal-Key": INTERNAL_KEY
                          }
                        )
        resp.raise_for_status()
        return resp.json()

    except httpx.RequestError as e:
        print(" NANTUCKET_LOG: Bot manager offline:", e)
        return {"status": False}

async def stop_and_delete_bot(user_id:int):
    await stop_bot_for_user_by_id(user_id)
    await delete_bot_for_user(user_id)

@app.get("/get_current_user_bot_status")
async def get_current_user_bot_status(user=Depends(get_current_user_id_from_jwt)):
    try:
        user_id = user["user_id"]
        resp = await http_get(
            f"http://bot_manager:9001/get_user_bot_status/{user_id}",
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
    try:
        answer = await http_post(f"http://bot_manager:9001/check_if_pair_valid",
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
    try:
        if Check_if_add_task_possible(db,user):
            return {"status":True}
        else:
            return {"status":False}
    except Exception as e:
        print(" NANTUCKET_LOG: backend: Check_if_add_task_possible_from_browser: ",e)
        return False

######################################################################################
#   W tej funkcji jest tak, to co chcemy updejtnąć w DB wysyłamy w {"update" : list  #
#   to co chcemy usunąć wysyłamy w {"remove":list                                    #
######################################################################################
@app.post("/update_tasks_in_db_from_browser")
def update_tasks_in_db_from_browser(inTasks: TaskUpdateRemoveRequest,background_tasks: BackgroundTasks, db: Session = Depends(get_db), user = Depends(get_current_user)):
    try:
        update_tasks_in_db(inTasks,background_tasks,db,user)
    except Exception as e:
        print(" NANTUCKET_LOG: backend: update_tasks_in_db_from_browser: ",e)
        raise HTTPException(500, "Failed to update task.")

@app.post("/update_tasks_in_db_from_bot_manager")
def update_tasks_in_db_from_bot_manager(inTasks: TaskUpdateRemoveRequest,background_tasks: BackgroundTasks, db: Session = Depends(get_db), user = None,_=Depends(verify_internal_call)):
    try:
        update_tasks_in_db(inTasks,background_tasks,db, user)
    except Exception as e:
        print(" NANTUCKET_LOG: backend: update_tasks_in_db_from_bot_manager: ", e)

def update_tasks_in_db(inTasks: TaskUpdateRemoveRequest,background_tasks: BackgroundTasks,db,user = None):
    try:
        print(" NANTUCKET_LOG: in tasks: ", inTasks)
        ## REMOVE,CREATE,UPDATE ##
        tasksToRemoveInBot,tasksToCreateInBot,tasksToUpdateInBot =  update_tasks_db_sync(inTasks,user,db)

        #### EXECUTE TASKS ####
        tasksToExecute = inTasks.execute
        tasksToExecuteInBot = []
        if tasksToExecute and user is not None:
            for task in tasksToExecute:
                tasksToExecuteInBot.append({"owner_id":user.id,"task_id":task})

        background_tasks.add_task(send_manager_tasks_to_remove_and_update,tasksToRemoveInBot,tasksToCreateInBot,tasksToUpdateInBot,tasksToExecuteInBot)

    except Exception as e:
        print(" NANTUCKET_LOG: backend: update_tasks_in_db: ", e)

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
                    # BLOKADA TASKÓW BEZ USDC/USDT
                    if not task_to_create.pair.upper().endswith("USDC") and not task_to_create.pair.upper().endswith("USDT"):
                        continue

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
        await http_post(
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
def get_task(task_id: int, db: Session = Depends(get_db), user=Depends(get_current_user_id_from_jwt)):
    try:
        user_id = user["user_id"]
        task = get_task_by_id(db, task_id, user_id)
        return task
    except Exception as e:
        print(" NANTUCKET_LOG: backend: get_task_by_id: ",e)
        raise HTTPException(500, "Failed to get task.")

@app.get("/get_user_tasks", response_model=list[TaskResponse])
def get_user_tasks(db: Session = Depends(get_db), user=Depends(get_current_user)):
    tasks = get_tasks_for_user(db, user.id)
    return tasks

@app.get("/get_user_tasks_light", response_model=list[TaskResponseLight])
async def get_user_tasks_light(db: Session = Depends(get_db), user=Depends(get_current_user_id_from_jwt)):
    try:
        user_id = user["user_id"]
        tasks = await http_get(
            f"http://bot_manager:9001/get_ui_tasks_info/{user_id}",
            headers={
                "X-Internal-Key": INTERNAL_KEY
            },
            timeout=3.0
        )
        return tasks.json()
    except Exception as e:
        print(e)
        return []

@app.get("/all_bots_start_tasks_request", response_model=TaskListResponse)
def all_bots_start_tasks_request(db: Session = Depends(get_db),_=Depends(verify_internal_call)):
    try:
        tasks = get_tasks_for_active_users(db)
        return {"tasks":tasks}
    except Exception as e:
        print(" NANTUCKET_LOG: backend: all_bots_start_tasks_request: ",e)
        return {"tasks":[]}

def delete_tasks(task_ids: list[int], db: Session):
    for task_id in task_ids:
        remove_task_from_db(task_id, db)

# Test Subscription
@app.post("/get_test_subscription")
async def get_test_subscription(db: Session = Depends(get_db), user=Depends(get_current_user)):
    try:
        if user.subscription_type != "Master":
            if user.subscription_status != "active":
                if user.subscription_type in ["Lite","Medium","Full"]:

                    await delete_user_tasks_in_db(db, user.id)
                    await delete_bot_for_user(user.id)
                    await start_bot_for_current_user(user)

                user.subscription_status = "active"
                user.subscription_type = "Try"

                db.commit()
                return {"status":"Try subscription active"}
            else:
                return {"status": "Cant subscribe 'Try'"}
        else:
            return {"status": "Subskrypcja master.. weź puknij sie w czoło"}
    except Exception as e:
        db.rollback()
        print(" NANTUCKET_LOG: backend: get_test_subscription: ",e)
        raise HTTPException(500, "Failed to get test subscription.")


# Payments router
@router.post("/payment/create-checkout-session")
async def create_checkout_session(plan: str,user=Depends(get_current_user),db=Depends(get_db)):
    try:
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

            success_url="https://nantucket.com.pl/payment_success",
            cancel_url="https://nantucket.com.pl/payment_failed",
        )

        return {"url": session.url}
    except Exception as e:
        print(" NANTUCKET_LOG: backend: create_checkout_session: ", e)
        raise HTTPException(500, "Failed to create checkout payment session.")

@router.delete("/user_stop_subscription_at_period_end")
def user_stop_subscription_at_period_end(
    user=Depends(get_current_user),
    db: Session = Depends(get_db)
):
    try:
        cancel_subscription_at_period_end(user)
        return {"status": "ok"}
    except Exception as e:
        print(" NANTUCKET_LOG: backend: user_stop_subscription_at_period_end: ", e)
        raise HTTPException(500, "Failed to stop subscription.")

def cancel_user_subscription_now(user: User):
    # natychmiastowe anulowanie
    try:
        if not user.subscription_id:
            return None

        return stripe.Subscription.delete(
            user.subscription_id
        )
    except Exception as e:
        print(" NANTUCKET_LOG: cancel_user_subscription_now ",e)
        raise HTTPException(500, "Failed to cancel subscription NOW.")

def cancel_subscription_at_period_end(user: User):
    try:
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

    except HTTPException as he:
        print("NANTUCKET: backend: cancel_subscription_at_period_end: ",he)
        raise he
    except Exception as e:
        print(" NANTUCKET_LOG: cancel_subscription_at_period_end ", e)
        raise HTTPException(500, "Failed to cancel subscription at period end.")

def process_stripe_event_db_logic(db: Session, event_type: str, data: dict):
    """
    Logika synchroniczna: SQL, Commit, Rollback.
    Zwraca tuple: (should_stop_bot: bool, user_id: int | None)
    """
    should_stop_bot = False
    target_user_id = None

    # Pomocnicza funkcja do szukania usera
    def get_user_by_stripe_id(customer_id):
        return db.query(User).filter(User.stripe_customer_id == customer_id).first()

    try:
        if event_type == "checkout.session.completed":
            user_id = data.get("client_reference_id")
            user = db.query(User).filter(User.id == user_id).first()
            if user:
                user.stripe_customer_id = data.get("customer")
                user.subscription_id = data.get("subscription")
                user.subscription_status = "active"
                if user.subscription_type == "Try":
                    change_tasks_from_try_to_normal_subscription(db, user.id)

        elif event_type == "invoice.paid":
            user = get_user_by_stripe_id(data.get("customer"))
            if user:
                user.subscription_status = "active"
                if user.subscription_type == "Try":
                    change_tasks_from_try_to_normal_subscription(db, user.id)

        elif event_type == "invoice.payment_failed":
            user = get_user_by_stripe_id(data.get("customer"))
            if user:
                user.subscription_status = "past_due"

        elif event_type in ("customer.subscription.created", "customer.subscription.updated"):
            user = get_user_by_stripe_id(data.get("customer"))
            if user:
                price_id = data["items"]["data"][0]["price"]["id"]
                sub_type = REVERSE_PRICE_MAP.get(price_id)
                if sub_type:
                    user.subscription_type = sub_type

                if event_type == "customer.subscription.updated":
                    status = data.get("status")
                    if status == "active":
                        user.subscription_status = "active"
                    elif status == "past_due":
                        user.subscription_status = "past_due"
                    elif status in ["unpaid", "canceled"]:
                        user.subscription_status = "inactive"
                        should_stop_bot = True
                        target_user_id = user.id

        elif event_type == "customer.subscription.deleted":
            user = get_user_by_stripe_id(data.get("customer"))
            if user:
                user.subscription_status = "inactive"
                should_stop_bot = True
                target_user_id = user.id

        db.commit()
        return should_stop_bot, target_user_id

    except Exception as e:
        db.rollback()
        print(f"Stripe DB Error: {e}")
        raise e

@router.post("/stripe/webhook")
async def stripe_webhook(request: Request, db: Session = Depends(get_db)):
    # 1. Pobieramy payload (to jest async, więc musi być w async def)
    payload = await request.body()
    sig = request.headers.get("stripe-signature")

    try:
        event = stripe.Webhook.construct_event(payload, sig, STRIPE_WEBHOOK_SECRET)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

    # 2. Delegujemy logikę bazy danych do ThreadPoola
    # Dzięki temu db.commit() nie blokuje innych użytkowników
    should_stop_bot, user_id = await run_in_threadpool(
        process_stripe_event_db_logic, db, event["type"], event["data"]["object"]
    )

    # 3. Jeśli logika bazy zdecydowała, że trzeba ubić bota – robimy to asynchronicznie
    if should_stop_bot and user_id:
        # Zakładam, że ta funkcja jest async
        await stop_bot_for_user_by_id(user_id)

    return {"status": "processed"}

# Router musi być na samym dole -> po zdefiniuwaniu wszysktich ścieżek
app.include_router(router)

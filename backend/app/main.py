import asyncio
from typing import Dict

from .database import Base, engine, get_db
from . import models
from sqlalchemy.orm import Session
from fastapi import Depends
import httpx
from fastapi import FastAPI, Depends, HTTPException
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from jose import jwt, JWTError
from passlib.context import CryptContext
from pydantic import BaseModel
from fastapi.middleware.cors import CORSMiddleware


# Sprawdzić o co chodzi z tym "CHANGE_THIS"
SECRET_KEY = "CHANGE_THIS"
ALGORITHM = "HS256"

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="login")

app = FastAPI(title="Bot SaaS Backend")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

#Startuje baze danych, z takimi modelami jak są - ale nie będzie później robić migracji bazy itp
# więc baza pozostanie bez zmian.
# @app.on_event("startup")
# def on_startup():
#     # tworzy tabele w bazie, jeśli ich nie ma
#     Base.metadata.create_all(bind=engine)

# MODELE

class RegisterRequest(BaseModel):
    username: str
    password: str


class UpdateMessageRequest(BaseModel):
    new_message: str


# AUTH

def hash_password(password: str) -> str:
    return pwd_context.hash(password)

def verify_password(password: str, hashed: str) -> bool:
    return pwd_context.verify(password, hashed)

def create_token(username: str) -> str:
    return jwt.encode({"sub": username}, SECRET_KEY, algorithm=ALGORITHM)

def decode_token(token: str) -> str:
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        return payload["sub"]
    except:
        raise HTTPException(status_code=401, detail="Invalid token")


async def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
):
    username = decode_token(token)
    user = get_user_by_username(db, username)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    return user



# API ROUTES

@app.post("/register")
async def register(req: RegisterRequest, db: Session = Depends(get_db)):
    username = req.username
    password = req.password
    email = req.email
    phone = req.phone

    existing = get_user_by_username(db, username)
    if existing:
        raise HTTPException(status_code=400, detail="User exists")

    user = create_user(db, username, password)

    async with httpx.AsyncClient() as client:
        await client.post("http://bot_manager:9001/start_worker", json={
            "username": username,
            "message": "Hello!"
        })

    return { "status": "registered" }


@app.post("/login")
async def login(
    form: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db),
):
    username = form.username
    password = form.password

    user = get_user_by_username(db, username)
    if not user:
        raise HTTPException(status_code=400, detail="Invalid credentials")

    if not verify_password(password, user.password_hash):
        raise HTTPException(status_code=400, detail="Invalid credentials")

    token = create_token(username)
    return {"access_token": token, "token_type": "bearer"}


@app.get("/me")
async def me(user = Depends(get_current_user)):
    return {"username": user.username}

@app.get("/print_all_users", response_model=Dict[str, models.UserPrint])
async def print_all_users(
        db: Session = Depends(get_db),
        # user = Depends(get_current_user) pełni rolę autoryzacji ! sprawdza czy user jest zalogowany !!
        user = Depends(get_current_user)
):
    return {
        userFromBase.username: {"username": userFromBase.username, "id": userFromBase.id}
        for userFromBase in db.query(models.User).all()
    }

@app.post("/update_message")
async def update_message(req: UpdateMessageRequest, user=Depends(get_current_user)):
    # users_db[user["username"]]["message"] = req.new_message
    return {"status": "updated"}

# Logout powinien odbywać sie za pośrednictwem frontendu - !! tzn frontent usuwa posiadany Token
# w backendzie nic się nie zmienia - po prostu frontend nie mając już tokena nie może nic zrobić.
@app.post("/logout")
async def logout(user=Depends(get_current_user)):
    return {"status": "logged_out"}

@app.delete("/user/delete")
async def delete_user(user=Depends(get_current_user)):
    username = user["username"]

    # 1. zatrzymanie workera
    # if username in workers:
    #     workers[username].cancel()
    #     del workers[username]
    #
    # # 2. usunięcie użytkownika
    # del users_db[username]

    return {"status": "deleted", "username": username}

# Helpery Do pracy z DB
def get_user_by_username(db: Session, username: str):
    return db.query(models.User).filter(models.User.username == username).first()


def create_user(db: Session, username: str, password: str, phone: str, email: str):
    hashed = hash_password(password)
    user = models.User(username=username, password_hash=hashed)
    db.add(user)
    db.commit()
    db.refresh(user)
    return user
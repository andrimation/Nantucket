from fastapi import FastAPI, Depends, HTTPException
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from jose import jwt, JWTError
from passlib.context import CryptContext
import string


SECRET_KEY = "CHANGE_THIS"
ALGORITHM = "HS256"

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="login")

def hash_password(password: str) -> str:
    return pwd_context.hash(password)

def verify_password(password: str, hashed: str) -> bool:
    return pwd_context.verify(password, hashed)

def create_token(user_id: int, email: str,subscriptionStatus: str,subscriptionOption: str, tasksPerSubscription: int) -> str:
    payload = {
        "sub": str(user_id),
        "email": email,
        "subscriptionStatus":subscriptionStatus,
        "subscriptionOption":subscriptionOption,
        "tasksPerSubscription":tasksPerSubscription
    }
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)

def decode_token(token: str) -> int:
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        return int(payload["sub"])
    except:
        raise HTTPException(status_code=401, detail="Invalid token")

def get_current_user_id_from_jwt(
    token: str = Depends(oauth2_scheme),
):
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        user_id = int(payload["sub"])
        email = payload["email"]
        subscriptionStatus = payload["subscriptionStatus"]
        subscriptionOption = payload["subscriptionOption"] ,
        tasksPerSubscription = payload["tasksPerSubscription"]

        return {"user_id":user_id,
                "email":email,
                "subscriptionStatus":subscriptionStatus,
                "subscriptionOption":subscriptionOption,
                "tasksPerSubscription":tasksPerSubscription
                }
    except JWTError:
        raise HTTPException(status_code=401, detail="Invalid or missing token")

    return int(payload["sub"])

def validate_password_strength(password: str) -> bool:
    if len(password) < 8:
        return False

    has_upper = False
    has_digit = False
    has_special = False

    special_chars = set(string.punctuation)

    for ch in password:
        if ch.isupper():
            has_upper = True
        elif ch.isdigit():
            has_digit = True
        elif ch in special_chars:
            has_special = True

        # szybkie wyjście
        if has_upper and has_digit and has_special:
            return True

    return False
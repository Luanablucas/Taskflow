from passlib.context import CryptContext
from datetime import datetime, timedelta
from dotenv import load_dotenv
import os
from jose import jwt

load_dotenv()

pwd_context = CryptContext(schemes=["bcrypt"])

def hash_password(password: str):
    return pwd_context.hash(password)

def verify_password(password: str, hash: str):
    return pwd_context.verify(password, hash)

def create_access_token(token_data: dict):
    expire_date = datetime.now() + timedelta(minutes=60)
    token_data["exp"] = expire_date
    return jwt.encode(claims=token_data, key=os.getenv("SECRET_KEY"), algorithm="HS256")

    
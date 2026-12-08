from passlib.context import CryptContext
from datetime import datetime, timedelta
from app.core.config import settings
from jose import jwt

pwd_context = CryptContext(schemes=["bcrypt"])

def hash_password(password: str):
    return pwd_context.hash(password)

def verify_password(password: str, hash: str):
    return pwd_context.verify(password, hash)

def create_access_token(token_data: dict):
    expire_date = datetime.now() + timedelta(minutes=60)
    token_data["exp"] = expire_date
    return jwt.encode(claims=token_data, key=settings.SECRET_KEY, algorithm="HS256")

    
from passlib.context import CryptContext
from datetime import datetime, timedelta, timezone
from app.core.config import settings
from jose import jwt

pwd_context = CryptContext(schemes=["bcrypt"])

def validate_password(password: str):
    if not any(c.isupper() for c in password):
        raise ValueError("A senha deve conter pelo menos uma letra maiúscula.")
    if not any(c.islower() for c in password):
        raise ValueError("A senha deve conter pelo menos uma letra minúscula.")
    if not any(c.isdigit() for c in password):
        raise ValueError("A senha deve conter pelo menos um número.")
    if len(password) < 8:
        raise ValueError("A senha deve ter pelo menos 8 caracteres.")
    return password

def hash_password(password: str):
    return pwd_context.hash(password)

def verify_password(password: str, hash: str):
    return pwd_context.verify(password, hash)

def create_access_token(token_data: dict):
    expire_date = datetime.now(timezone.utc) + timedelta(minutes=60)
    token_data["exp"] = expire_date
    return jwt.encode(claims=token_data, key=settings.SECRET_KEY, algorithm="HS256")

        
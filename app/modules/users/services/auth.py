from jose import jwt    
from fastapi import Depends, HTTPException
from fastapi.security import OAuth2PasswordBearer
from app.core.config import settings
from app.modules.users.models.user import Token
from app.modules.users.models.user_db import User
from app.core.database import db
from datetime import datetime, timezone, timedelta

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/users/login")

secret_key = settings.SECRET_KEY
algorithm = "HS256"
token_expiration_minutes = 60

def create_access_token(token_data: dict):
    expire_date = datetime.now(timezone.utc) + timedelta(minutes=token_expiration_minutes)
    token_data["exp"] = expire_date
    return jwt.encode(claims=token_data, key=secret_key, algorithm=algorithm)

async def get_current_user(token: str = Depends(oauth2_scheme)):
    try:
        payload = jwt.decode(token, secret_key, algorithms=[algorithm])
        user_id: str = payload.get("sub")
        if user_id is None:
            raise HTTPException(status_code=401, detail="Token inválido")
        token_data = Token(sub=user_id)
    except jwt.JWTError:
        raise HTTPException(status_code=401, detail="Token inválido")

    user_db = await db.find_one(Model=User, query=User.id == token_data.sub)
    if user_db is None:
        raise HTTPException(status_code=401, detail="Token inválido")
    return user_db
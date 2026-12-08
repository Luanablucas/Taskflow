from app.modules.users.models.user import  Login, Token
from app.modules.users.models.user_db import User
from app.core.database import db
from app.modules.users.services.passwords import verify_password
from app.modules.users.services.passwords import create_access_token
from fastapi import HTTPException

async def login(user: Login):
    user_db = await db.find_one(Model=User, query=User.email == user.email) #buscar o usuário no banco de dados com base no email fornecido
    if user_db is None:
        raise HTTPException(status_code=401, detail="Email ou senha inválido")
    is_valid = verify_password(password=user.password, hash=user_db.password)
    if is_valid is False:
        raise HTTPException(status_code=401, detail="Email ou senha inválido")
    token_data = Token(id=user_db.id, email=user_db.email, name=user_db.name)
    return create_access_token(token_data=token_data.model_dump())
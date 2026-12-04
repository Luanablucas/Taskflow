from app.modules.users.models import SignUp, Login, Token
from app.core.database import db
from app.modules.users.services import hash_password, verify_password
from app.modules.users.services import create_access_token
from fastapi import HTTPException

async def create_user(user: SignUp):
    user.password = hash_password(password=user.password)
    await db.save(user)

async def login(user: Login):
    user_db = await db.find_one(Model=SignUp, query=SignUp.email == user.email)
    is_valid = verify_password(password=user.password, hash=user_db.password)
    if not is_valid or user_db is None:
        raise HTTPException(status_code=401, detail="Email ou senha inválido")
    token_data = Token(id=user_db.id, email=user_db.email, name=user_db.name)
    return create_access_token(token_data=token_data.model_dump())



from app.modules.users.models.user_db import User
from app.modules.users.models.user import SignUp, RegisterMessage
from app.core.database import db
from app.modules.users.services.passwords import hash_password
from fastapi import HTTPException 

async def create_user(signup_user: SignUp):
    if await db.find_one(Model=User, query=User.email == signup_user.email):
        raise HTTPException(status_code=409, detail="Email já existe")
    user = User(
        name=signup_user.name,
        phone=signup_user.phone,
        email=signup_user.email,
        password=hash_password(signup_user.password)
    )
    await db.save(user)

    return RegisterMessage(
        message="Usuário criado com sucesso",
        email=user.email
    )
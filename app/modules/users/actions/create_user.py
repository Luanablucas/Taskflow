from app.modules.users.models.user import SignUp
from app.core.database import db
from app.modules.users.services.passwords import hash_password
from fastapi import HTTPException 

async def create_user(user: SignUp):
    if await db.find_one(Model=SignUp, query=SignUp.email == user.email):
        raise HTTPException(status_code=409, detail="Email já existe")
    user.password = hash_password(password=user.password)
    await db.save(user)

from app.modules.users.models.user_db import User
from app.modules.users.services.passwords import verify_password
from app.modules.users.services.passwords import hash_password
from fastapi import HTTPException 
from app.core.database import db

async def change_password(dados, user):
    if not verify_password(dados.senha_atual, user.password):
        raise HTTPException(status_code=400, detail="Senha atual incorreta")
    user.password = hash_password(dados.nova_senha)
    await db.save(user)





from app.modules.users.models.user import Token, AuthMessage
from app.modules.users.models.user_db import User
from app.core.database import db
from app.modules.users.services.passwords import verify_password
from app.modules.users.services.passwords import create_access_token
from fastapi import HTTPException
from fastapi.security import OAuth2PasswordRequestForm
from app.utils.string import to_lower_case

async def login(form: OAuth2PasswordRequestForm):
    user_db = await db.find_one(Model=User, query=User.email == to_lower_case(form.username)) #buscar o usuário no banco de dados com base no email fornecido
    if user_db is None:
        raise HTTPException(status_code=401, detail="Email ou senha inválido")
    is_valid = verify_password(password=form.password, hash=user_db.password)
    if is_valid is False:
        raise HTTPException(status_code=401, detail="Email ou senha inválido")
    token_data = Token(id=user_db.id, email=user_db.email, name=user_db.name)
    return AuthMessage(access_token=create_access_token(token_data=token_data.model_dump()))
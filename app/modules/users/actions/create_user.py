from app.modules.users.models.user_db import User
from app.modules.users.models.user import SignUp, RegisterMessage
from app.core.database import db
from app.modules.users.services.passwords import hash_password
from fastapi import HTTPException 
from datetime import datetime, timezone, timedelta
from app.core.email import enviar_email
from app.modules.users.models.email_verification import EmailVerification
from app.modules.users.services.tokens import gerar_token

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

    token_puro, token_hash = gerar_token()
    verificacao = EmailVerification(
        user_id=str(user.id),
        token_hash=token_hash,
        expira_em=datetime.now(timezone.utc) + timedelta(hours=24),
    )
    await db.save(verificacao)

    enviar_email(
        user.email,
        "Confirme seu e-mail",
        f"Seu código de verificação: {token_puro}\nEle expira em 24 horas.",
    )

    return RegisterMessage(
        message="Usuário criado com sucesso",
        email=user.email
    )
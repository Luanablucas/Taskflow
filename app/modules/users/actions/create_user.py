from app.modules.users.models.user_db import User
from app.modules.users.models.user import SignUp, RegisterMessage
from app.core.database import db
from app.modules.users.services.passwords import hash_password
from fastapi import HTTPException 
from datetime import datetime, timezone, timedelta
from app.core.email import enviar_email
from app.modules.users.models.email_verification import EmailVerification
from app.modules.users.services.tokens import gerar_token

# Cadastro: cria o usuário, gera o código de verificação de e-mail (24h) e manda esse código por e-mail.
async def create_user(signup_user: SignUp):
    # Confere antes para devolver um 409 com mensagem clara. O índice unique do e-mail (user_db.py) é a garantia final
    # caso dois cadastros com o mesmo e-mail cheguem ao mesmo tempo.
    if await db.find_one(Model=User, query=User.email == signup_user.email):
        raise HTTPException(status_code=409, detail="Email já existe")
    user = User(
        name=signup_user.name,
        phone=signup_user.phone,
        email=signup_user.email,
        # Salva o hash bcrypt, nunca a senha pura: se o banco vazar, as senhas não aparecem.
        password=hash_password(signup_user.password)
    )
    await db.save(user)

    # Mesmo esquema do reset de senha: o código puro vai no e-mail e só o hash fica no banco.
    # O user.id só existe depois do db.save acima, por isso a verificação é criada depois de salvar o usuário.
    token_puro, token_hash = gerar_token()
    verificacao = EmailVerification(
        user_id=str(user.id),
        token_hash=token_hash,
        expira_em=datetime.now(timezone.utc) + timedelta(hours=24),
    )
    await db.save(verificacao)

    # De propósito, o login NÃO é bloqueado para quem ainda não verificou o e-mail: o código só marca email_verificado=True.
    # Obs: se o envio do e-mail falhar, o usuário já está salvo no banco.
    enviar_email(
        user.email,
        "Confirme seu e-mail",
        f"Seu código de verificação: {token_puro}\nEle expira em 24 horas.",
    )

    return RegisterMessage(
        message="Usuário criado com sucesso",
        email=user.email
    )
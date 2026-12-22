import logging
from app.modules.users.services.tokens import gerar_token, calcular_hash
from app.core.database import db
from app.modules.users.models.user_db import User
from app.modules.users.models.password_reset import PasswordReset
from datetime import datetime, timezone, timedelta
from app.core.email import enviar_email

logger = logging.getLogger(__name__)


# Esqueci a senha: se o e-mail tiver conta, gera um código que vale 30 minutos e manda por e-mail.
async def forgot_password(dados):
    user_db = await db.find_one(Model=User, query=User.email == dados.email)
    # E-mail não cadastrado: sai sem erro nenhum. O router responde 202 com a mesma mensagem nos dois casos,
    # para ninguém usar esta rota para descobrir quais e-mails têm conta.
    if user_db is None:
        return
    
    # O código puro vai só no e-mail; no banco fica o hash.
    token_puro, token_hash = gerar_token()

    reset = PasswordReset(
        user_id=str(user_db.id),
        token_hash=token_hash,
        expira_em=datetime.now(timezone.utc) + timedelta(minutes=30),
    )
    await db.save(reset)
    # Loga só o user_id, nunca o código.
    logger.info("Reset de senha solicitado: user_id=%s", user_db.id)

    enviar_email(
        user_db.email,
        "Redefinição de senha",
        f"Seu código para redefinir a senha: {token_puro}\nEle expira em 30 minutos.",                                      
    )
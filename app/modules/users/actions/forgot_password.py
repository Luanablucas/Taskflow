import logging
import secrets
import hashlib
from app.core.database import db
from app.modules.users.models.user_db import User
from app.modules.users.models.password_reset import PasswordReset
from datetime import datetime, timezone, timedelta
from app.core.email import enviar_email

logger = logging.getLogger(__name__)


async def forgot_password(dados):
    user_db = await db.find_one(Model=User, query=User.email == dados.email)
    if user_db is None:
        return
    
    token_puro = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(token_puro.encode('utf-8')).hexdigest()

    reset = PasswordReset(
        user_id=str(user_db.id),
        token_hash=token_hash,
        expira_em=datetime.now(timezone.utc) + timedelta(minutes=30),
    )
    await db.save(reset)
    logger.info("Reset de senha solicitado: user_id=%s", user_db.id)

    enviar_email(
        user_db.email,
        "Redefinição de senha",
        f"Seu código para redefinir a senha: {token_puro}\nEle expira em 30 minutos.",                                      
    )
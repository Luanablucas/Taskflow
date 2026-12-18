import logging
from app.modules.users.models.user import Token, AuthMessage
from app.modules.users.models.user_db import User
from app.core.database import db
from app.modules.users.services.passwords import verify_password
from app.modules.users.services.auth import create_access_token
from fastapi import HTTPException
from fastapi.security import OAuth2PasswordRequestForm
from app.utils.string import to_lower_case
from datetime import timezone, datetime, timedelta
from app.modules.users.services.bloqueio import MAX_TENTATIVAS, MINUTOS_BLOQUEIO, minutos_restantes
from app.modules.users.services.auth import create_access_token, criar_refresh_token

logger = logging.getLogger(__name__)

async def login(form: OAuth2PasswordRequestForm):
    user_db = await db.find_one(
    Model=User,
    query=User.email == to_lower_case(form.username),
    tz_info=timezone.utc,
    ) #buscar o usuário no banco de dados com base no email fornecido

    agora = datetime.now(timezone.utc)

    # Email inexistente
    if user_db is None:
        raise HTTPException(status_code=401, detail="Email ou senha inválido")

    # Conta bloqueada: 423, sem nem olhar a senha 
    if user_db.bloqueado_ate is not None and user_db.bloqueado_ate > agora:
        minutos = minutos_restantes(user_db.bloqueado_ate, agora)
        raise HTTPException(status_code=423, detail=f"Conta bloqueada. Tente novamente em {minutos} minutos")

    # Senha errada: soma a tentativa e na quinta, bloqueia
    if not verify_password(password=form.password, hash=user_db.password):
        user_db.tentativas_falhas += 1
        logger.warning("Login falhou para user_id=%s (tentativa %d)", user_db.id, user_db.tentativas_falhas)
    
        if user_db.tentativas_falhas >= MAX_TENTATIVAS:
            user_db.bloqueado_ate = agora + timedelta(minutes=MINUTOS_BLOQUEIO)
            user_db.tentativas_falhas = 0
            logger.warning("Conta bloqueada por %d minutos: user_id=%s", MINUTOS_BLOQUEIO, user_db.id)
                    
        await db.save(user_db)
        raise HTTPException(status_code=401, detail="Email ou senha inválido")
        
    # Senha certa: zera tudo e devolve o token
    user_db.tentativas_falhas = 0
    user_db.bloqueado_ate = None
    await db.save(user_db)
    token_data = Token(sub=str(user_db.id))
    return AuthMessage(
        access_token=create_access_token(token_data=token_data.model_dump()),
        refresh_token=await criar_refresh_token(str(user_db.id)),
    )
    

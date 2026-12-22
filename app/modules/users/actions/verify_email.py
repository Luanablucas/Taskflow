import logging
from datetime import datetime, timezone
from fastapi import HTTPException
from app.core.database import db
from app.modules.users.models.user_db import User
from app.modules.users.models.email_verification import EmailVerification
from app.modules.users.services.tokens import calcular_hash

logger = logging.getLogger(__name__)

# Confirma o e-mail com o código enviado no cadastro. Mesmo esquema do reset de senha, mas marca email_verificado.
async def verify_email(dados):
    # O banco guarda só o hash do código, então a busca é pelo hash do que chegou.
    token_hash = calcular_hash(dados.token)
    verificacao = await db.find_one(
        Model=EmailVerification,
        query=EmailVerification.token_hash == token_hash,
        tz_info=timezone.utc,
    )

    agora = datetime.now(timezone.utc)

    # Recusa código inexistente, já usado ou vencido (24h). A data é conferida aqui porque o TTL do Mongo
    # pode demorar até ~60s para apagar o documento.
    if verificacao is None or verificacao.usado_em is not None or verificacao.expira_em < agora:
        logger.warning("Tentativa de verificação com token inválido, usado ou expirado")
        raise HTTPException(status_code=400, detail="Token inválido ou expirado")

    # Marca o e-mail como verificado. Hoje o login não depende disso; é só informação (aparece no /me).
    user = await db.find_one(Model=User, query=User.id == verificacao.user_id)
    user.email_verificado = True 
    await db.save(user)

    # Queima o código: com usado_em preenchido, ele não pode ser usado de novo.
    verificacao.usado_em = agora
    await db.save(verificacao)
    logger.info("E-mail verificado: user_id=%s", user.id)
import logging
from app.modules.users.services.tokens import calcular_hash
from app.core.database import db
from app.modules.users.models.user_db import User
from app.modules.users.models.password_reset import PasswordReset
from datetime import datetime, timezone
from fastapi import HTTPException
from app.modules.users.services.passwords import hash_password

logger = logging.getLogger(__name__)

# Redefinir a senha com o código recebido por e-mail no forgot-password.
async def reset_password(dados):
    # Transforma o código recebido em hash
    token_hash = calcular_hash(dados.token)
    reset = await db.find_one(
        Model=PasswordReset,
        query=PasswordReset.token_hash == token_hash,
        tz_info=timezone.utc,
    )

    # A hora é guardada numa variável porque ela é usada duas vezes: para conferir a validade e para preencher o usado_em. Assim, as duas usam exatamente o mesmo instante.
    agora = datetime.now(timezone.utc)

    # Recusa código inexistente, já usado ou vencido. O TTL do Mongo apaga os vencidos com atraso de até ~60s,
    # por isso a data também é conferida aqui.
    if reset is None or reset.usado_em is not None or reset.expira_em < agora:
        logger.warning("Tentativa de reset com token inválido, usado ou expirado")
        raise HTTPException(status_code=400, detail="Token inválido ou expirado")

    # Busca o usuário pelo ID
    user = await db.find_one(Model=User, query=User.id == reset.user_id)
    # Troca a senha pelo hash da nova (Igual no cadastro, com bcrypt)
    user.password = hash_password(dados.nova_senha)
    # Salva a nova senha
    await db.save(user)

    # Queima de código
    reset.usado_em = agora
    await db.save(reset)
    # Obs: os refresh tokens antigos do usuário continuam valendo depois do reset (as sessões abertas não são encerradas).
    logger.info("Senha redefinida: user_id=%s", user.id)
import logging
from datetime import datetime, timezone
from fastapi import HTTPException
from app.core.database import db
from app.modules.users.models.user import Token, AuthMessage
from app.modules.users.models.refresh_token import RefreshToken
from app.modules.users.services.tokens import calcular_hash
from app.modules.users.services.auth import create_access_token, criar_refresh_token

logger = logging.getLogger(__name__)

# Refresh: troca um refresh token válido por um par novo (access + refresh).
# Rotação: cada refresh token só serve uma vez. Se um vazar e alguém usar, o token velho já não vale mais nada.
async def renovar_token(dados):
    # Buscar o token pelo hash
    token_hash = calcular_hash(dados.refresh_token)
    refresh = await db.find_one(
        Model=RefreshToken,
        query=RefreshToken.token_hash == token_hash,
        tz_info=timezone.utc,
    )

    agora = datetime.now(timezone.utc)

    # refresh is None: o código não existe, porque é inventado ou já foi apagado pelo TTL;
    # revogado_em is not None: o token já foi usado num refresh, ou passou por um logout;
    # expira_em < agora: o prazo de 7 dias venceu. O TTL do Mongo apaga os vencidos, mas ele roda a cada ~60 segundos. Por isso, conferimos o prazo também aqui.  
    if refresh is None or refresh.revogado_em is not None or refresh.expira_em < agora:
        # Mesmo 401 para os três casos: a resposta não diz se o token existe, foi revogado ou venceu.
        logger.warning("Tentativa de refresh com token inválido, revogado ou expirado")
        raise HTTPException(status_code=401, detail="Refresh token inválido ou expirado")

    # O token usado morre. Ele é REVOGADO antes de criar o novo. 
    refresh.revogado_em = agora
    await db.save(refresh)

    # A senha não entra aqui: quem prova a identidade é o próprio refresh token
    logger.info("Token renovado: user_id=%s", refresh.user_id)
    token_data = Token(sub=refresh.user_id)
    return AuthMessage(
        access_token=create_access_token(token_data=token_data.model_dump()),
        refresh_token=await criar_refresh_token(refresh.user_id),
    )


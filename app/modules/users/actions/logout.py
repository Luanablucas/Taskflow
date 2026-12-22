import logging
from datetime import datetime, timezone
from app.core.database import db
from app.modules.users.models.refresh_token import RefreshToken
from app.modules.users.services.tokens import calcular_hash

# Registrador do arquivo
logger = logging.getLogger(__name__)

# Função: Espera receber dados
async def logout(dados):

    # O banco não guarda o código, só o hash dele
    token_hash = calcular_hash(dados.refresh_token)

#   find_one: busca um documento, ou devolve None se não achar nenhum.
#   Model=RefreshToken: procura na coleção refresh_tokens, e devolve o resultado como um objeto RefreshToken (com .user_id, .revogado_em etc.).
#   query=RefreshToken.token_hash == token_hash: o filtro, ou seja, "o documento cujo token_hash é igual ao hash que calculei".
#   tz_info=timezone.utc: faz as datas voltarem do banco com fuso horário. Aqui ele não é estritamente necessário, porque não comparamos datas. Mas mantém o padrão.
    
    refresh = await db.find_one(
        Model=RefreshToken,
        query=RefreshToken.token_hash == token_hash,
        tz_info=timezone.utc,
    )
#   se o token não existe, ou se ele já foi revogado, termina aqui
    # Não dá erro: o router responde 204 de qualquer jeito. Assim o logout é idempotente (chamar duas vezes dá o mesmo
    # resultado) e a rota não revela se um token existe ou não.
    if refresh is None or refresh.revogado_em is not None:
        return

#   Só chega aqui um token que existe e está ativo.
#   A primeira linha preenche o revogado_em com a data e a hora atuais, em UTC. Nesse momento, a mudança está só na memória, no objeto Python.
#   O db.save(refresh) grava a mudança no Mongo. Como o objeto já tem um id (ele veio do banco), o save atualiza o documento existente, em vez de criar outro.
    
    refresh.revogado_em = datetime.now(timezone.utc)
    await db.save(refresh)

    # Registra quem saiu
    logger.info("Logout: user_id=%s", refresh.user_id)

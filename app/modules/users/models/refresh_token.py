from pyodmongo import DbModel
from pymongo import IndexModel, ASCENDING
from datetime import datetime
from typing import ClassVar

class RefreshToken(DbModel):
    _collection: ClassVar = "refresh_tokens"
    _indexes: ClassVar = [
        IndexModel([("expira_em", ASCENDING)], name="ttl_expira_em", expireAfterSeconds=0),
    ]
    user_id: str
    token_hash: str
    expira_em: datetime
    revogado_em: datetime | None = None

# _collection: o nome da coleção no Mongo.
# _indexes: é o mesmo índice TTL do PasswordReset e do EmailVerification. Quando passar o horário do expira_em, o próprio Mongo apaga o documento sozinho. Assim, os tokens vencidos não acumulam no banco.
# user_id: de quem é o token. Quando alguém usar o refresh token, a API vai saber para qual usuário gerar o access token novo.
# token_hash: o hash do código, nunca o código puro. É a mesma regra do reset: se alguém conseguir ler o banco, não consegue usar os tokens que estão lá.
# expira_em: até quando o token vale. Vamos usar 7 dias.
# revogado_em: é a única novidade. Ele começa como None (o token está ativo). No logout e no /refresh (rotação: o token usado é revogado e um novo é criado), recebe a data e hora, e o token deixa de valer.
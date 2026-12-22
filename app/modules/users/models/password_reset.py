from pyodmongo import DbModel
from pymongo import IndexModel, ASCENDING
from datetime import datetime
from typing import ClassVar

# Pedido de redefinição de senha, criado no forgot-password: de quem é, o hash do código enviado por e-mail,
# até quando vale (30 minutos) e se já foi usado.
class PasswordReset(DbModel):
    _collection: ClassVar = "password_resets"
    # Índice TTL: o Mongo apaga sozinho os pedidos vencidos, para não acumularem no banco.
    # Como ele roda só a cada ~60 segundos, o reset_password também confere o expira_em.
    _indexes: ClassVar = [
        IndexModel([("expira_em", ASCENDING)], name="ttl_expira_em", expireAfterSeconds=0),
    ]
    user_id: str
    token_hash: str
    expira_em: datetime
    # Preenchido quando o código é usado: impede usar o mesmo código duas vezes.
    usado_em: datetime  | None = None
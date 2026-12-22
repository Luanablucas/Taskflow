from pyodmongo import DbModel
from pymongo import IndexModel, ASCENDING
from datetime import datetime
from typing import ClassVar

# Código de verificação de e-mail, criado no cadastro. Mesma ideia do PasswordReset: guarda só o hash do código,
# vale 24 horas e só pode ser usado uma vez.
class EmailVerification(DbModel):
    _collection: ClassVar = "email_verifications"
    # Índice TTL: com expireAfterSeconds=0, o Mongo apaga o documento assim que passa o horário de expira_em.
    # O apagador do Mongo roda mais ou menos a cada 60 segundos, por isso o verify_email também compara a data por conta própria.
    _indexes: ClassVar = [
        IndexModel([("expira_em", ASCENDING)], name="ttl_expira_em", expireAfterSeconds=0),
    ]
    user_id: str
    token_hash: str
    expira_em: datetime 
    # None = código ainda não usado. Em vez de apagar o documento depois do uso, marca a data:
    # assim uma segunda tentativa com o mesmo código é recusada.
    usado_em: datetime | None = None




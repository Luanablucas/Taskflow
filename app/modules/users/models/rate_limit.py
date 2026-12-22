from pyodmongo import DbModel
from pymongo import IndexModel, ASCENDING
from datetime import datetime
from typing import ClassVar

class RateLimit(DbModel):
    _collection: ClassVar = "rate_limits"
    _indexes: ClassVar = [
        IndexModel([("expira_em", ASCENDING)], name="ttl_expira_em", expireAfterSeconds=0),
    ]
    #Identifica quem está pedindo e onde, por exemplo "login:189.40.12.7". A rota entra na chave para que cada rota tenha o seu próprio contador. Errar o login 10 vezes não deve bloquear o /refresh da mesma pessoa.
    chave: str
    #Quantos pedidos esse IP fez nessa rota dentro da janela atual. Começa em 0.
    contador: int = 0
    #Quando a janela termina. Ele tem dois papéis: é o horário em que o contador "zera" (na prática, o documento some) e também é a base do cálculo do Retry-After
    expira_em: datetime


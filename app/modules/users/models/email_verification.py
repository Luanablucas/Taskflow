from pyodmongo import DbModel
from pymongo import IndexModel, ASCENDING
from datetime import datetime
from typing import ClassVar

class EmailVerification(DbModel):
    _collection: ClassVar = "email_verifications"
    _indexes: ClassVar = [
        IndexModel([("expira_em", ASCENDING)], name="ttl_expira_em", expireAfterSeconds=0),
    ]
    user_id: str
    token_hash: str
    expira_em: datetime 
    usado_em: datetime | None = None




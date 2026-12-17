from pyodmongo import DbModel, Field
from typing import ClassVar
from pydantic import EmailStr
from datetime import datetime


class User(DbModel):
    name: str
    phone: str
    email: EmailStr = Field(index=True, unique=True)
    password: str
    _collection: ClassVar = "users"
    tentativas_falhas: int = 0 
    bloqueado_ate: datetime | None = None
    email_verificado: bool = False
from pyodmongo import DbModel, Field
from typing import ClassVar
from pydantic import EmailStr


class User(DbModel):
    name: str
    phone: str
    email: EmailStr = Field(index=True, unique=True)
    password: str
    _collection: ClassVar = "users"
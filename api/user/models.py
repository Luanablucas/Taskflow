from pyodmongo import DbModel, MainBaseModel
from typing import ClassVar
from pydantic import EmailStr, Field

class SignUp(DbModel):
    name: str
    phone: str = Field(max_length=11, min_length=11)
    email: EmailStr
    password: str
    _collection: ClassVar = "users"

class Login(MainBaseModel):
    email: EmailStr
    password: str

class Token(MainBaseModel):
    id: str
    name: str
    email: str




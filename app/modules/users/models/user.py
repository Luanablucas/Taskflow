from pyodmongo import DbModel, MainBaseModel, Field
from typing import ClassVar
from pydantic import EmailStr, field_validator
from app.utils.string import to_lower_case
from app.modules.users.services.passwords import validate_password

class SignUp(DbModel):
    name: str
    phone: str = Field(max_length=11, min_length=11)
    email: EmailStr = Field(index=True, unique=True)
    password: str
    _collection: ClassVar = "users"

    @field_validator("email", mode="after")
    @classmethod
    def validate_email(cls, value):
        return to_lower_case(value)

    @field_validator("password", mode="after")
    @classmethod
    def validate_password_register(cls, value):
        return validate_password(value)

class Login(MainBaseModel):
    email: EmailStr
    password: str

    @field_validator("email", mode="after")
    @classmethod
    def validate_email(cls, value):
        return to_lower_case(value)

class Token(MainBaseModel):
    id: str
    name: str
    email: str




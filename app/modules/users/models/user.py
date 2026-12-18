from pyodmongo import MainBaseModel, Field
from pydantic import EmailStr, field_validator
from app.utils.string import to_lower_case
from app.modules.users.services.passwords import validate_password

class SignUp(MainBaseModel):
    name: str
    phone: str = Field(max_length=11, min_length=11)
    email: EmailStr 
    password: str

    @field_validator("email", mode="after")
    @classmethod
    def validate_email(cls, value):
        return to_lower_case(value)

    @field_validator("password", mode="after")
    @classmethod
    def validate_password_register(cls, value):
        return validate_password(value)

class RegisterMessage(MainBaseModel):
    message: str
    email: EmailStr

class Login(MainBaseModel):
    email: EmailStr
    password: str

    @field_validator("email", mode="after")
    @classmethod
    def validate_email(cls, value):
        return to_lower_case(value)

class Token(MainBaseModel):
    sub: str

class AuthMessage(MainBaseModel):
    access_token: str
    token_type: str = "bearer"
    refresh_token: str

class UserResponse(MainBaseModel):
    name: str
    phone: str
    email: EmailStr
    email_verificado: bool

class PasswordChange(MainBaseModel):
    senha_atual: str
    nova_senha: str

    @field_validator("nova_senha", mode="after")
    @classmethod
    def validate_password_register(cls, value):
        return validate_password(value)

class EsqueciSenha(MainBaseModel):
    email: EmailStr

    @field_validator("email", mode="after")
    @classmethod
    def validate_email(cls, value):
        return to_lower_case(value)

class RedefinirSenha(MainBaseModel):
    token: str
    nova_senha: str

    @field_validator("nova_senha", mode="after")
    @classmethod
    def validate_password_register(cls, value):
        return validate_password(value)

class VerificarEmail(MainBaseModel):
    token: str

class RenovarToken(MainBaseModel):
    refresh_token: str

class EncerrarSessao(MainBaseModel):
    refresh_token: str



    
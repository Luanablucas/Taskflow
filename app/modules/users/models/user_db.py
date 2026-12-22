from pyodmongo import DbModel, Field
from typing import ClassVar
from pydantic import EmailStr
from datetime import datetime


# Documento salvo no Mongo, na coleção 'users'. Por ser DbModel, ganha um id e pode ser usado com db.save e db.find_one.
# Os formatos de entrada e saída da API ficam em user.py.
class User(DbModel):
    name: str
    phone: str
    # index + unique: o próprio Mongo garante que não existem dois usuários com o mesmo e-mail,
    # mesmo que dois cadastros cheguem ao mesmo tempo. O índice também deixa rápida a busca por e-mail no login.
    email: EmailStr = Field(index=True, unique=True)
    # Guarda o hash bcrypt da senha, nunca a senha pura (veja create_user).
    password: str
    _collection: ClassVar = "users"
    # Controle do bloqueio do login (actions/login.py e services/bloqueio.py): quantas senhas erradas seguidas
    # e até quando a conta fica bloqueada. None = não está bloqueada.
    tentativas_falhas: int = 0 
    bloqueado_ate: datetime | None = None
    # Começa False e vira True no /verify-email. De propósito, o login NÃO exige e-mail verificado;
    # por enquanto o campo só informa (aparece no /me).
    email_verificado: bool = False
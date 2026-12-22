# Formatos de entrada e saída da API: o que chega no body e o que é devolvido na resposta.
# São MainBaseModel, e não DbModel: não viram coleção no Mongo, só validam e moldam os dados.
# O documento salvo no banco é o User de user_db.py.
from pyodmongo import MainBaseModel, Field
from pydantic import EmailStr, field_validator
from app.utils.string import to_lower_case
from app.modules.users.services.passwords import validate_password

# Body do cadastro. É separado do User do banco para o cliente não conseguir mandar campos internos
# (tentativas_falhas, bloqueado_ate, email_verificado...).
class SignUp(MainBaseModel):
    name: str
    # Exatamente 11 caracteres (DDD + celular). Obs: só confere o tamanho, não se são todos números.
    phone: str = Field(max_length=11, min_length=11)
    email: EmailStr 
    password: str

    # mode="after": roda depois que o EmailStr já validou o formato; aí só falta passar para minúsculas,
    # para que o cadastro e o login comparem sempre o mesmo texto.
    @field_validator("email", mode="after")
    @classmethod
    def validate_email(cls, value):
        return to_lower_case(value)

    # As regras de senha forte ficam em services/passwords.py para serem reaproveitadas no cadastro, na troca e no reset.
    # O ValueError lançado lá é transformado pelo Pydantic numa resposta 422 com a mensagem.
    @field_validator("password", mode="after")
    @classmethod
    def validate_password_register(cls, value):
        return validate_password(value)

# Resposta do cadastro: só mensagem e e-mail. Nunca devolve a senha (nem o hash).
class RegisterMessage(MainBaseModel):
    message: str
    email: EmailStr

# Login em formato JSON. Obs: hoje a rota /login usa o OAuth2PasswordRequestForm (formulário) e esta classe não é usada.
class Login(MainBaseModel):
    email: EmailStr
    password: str

    @field_validator("email", mode="after")
    @classmethod
    def validate_email(cls, value):
        return to_lower_case(value)

# O que vai dentro do JWT: só o 'sub' (subject = id do usuário). O JWT é assinado, mas não é criptografado:
# qualquer um consegue ler o conteúdo dele, por isso nada sensível entra aqui. O 'exp' é colocado em create_access_token.
class Token(MainBaseModel):
    sub: str

# Resposta do login e do refresh. token_type="bearer" é o padrão do OAuth2: o cliente manda o access token
# no cabeçalho 'Authorization: Bearer <token>'. O refresh_token serve para pedir um novo par quando o access vencer.
class AuthMessage(MainBaseModel):
    access_token: str
    token_type: str = "bearer"
    refresh_token: str

# Resposta do /me: escolhe a dedo o que sai. Com response_model=UserResponse no router, campos como password
# e tentativas_falhas são cortados da resposta, mesmo que o objeto vindo do banco os tenha.
class UserResponse(MainBaseModel):
    name: str
    phone: str
    email: EmailStr
    email_verificado: bool

# Troca de senha estando logada. Pede a senha atual para confirmar que é a dona da conta:
# quem roubou só o token não sabe a senha. Só a nova passa pelas regras de senha forte.
class PasswordChange(MainBaseModel):
    senha_atual: str
    nova_senha: str

    @field_validator("nova_senha", mode="after")
    @classmethod
    def validate_password_register(cls, value):
        return validate_password(value)

# Esqueci a senha: só o e-mail, também em minúsculas para achar o usuário do mesmo jeito que no login.
class EsqueciSenha(MainBaseModel):
    email: EmailStr

    @field_validator("email", mode="after")
    @classmethod
    def validate_email(cls, value):
        return to_lower_case(value)

# Redefinir a senha: o código recebido por e-mail + a nova senha (que também passa pelas regras de senha forte).
class RedefinirSenha(MainBaseModel):
    token: str
    nova_senha: str

    @field_validator("nova_senha", mode="after")
    @classmethod
    def validate_password_register(cls, value):
        return validate_password(value)

# Código de verificação recebido por e-mail no cadastro.
class VerificarEmail(MainBaseModel):
    token: str

# RenovarToken e EncerrarSessao têm o mesmo campo, mas são classes separadas: cada rota tem o seu formato
# e, se uma mudar no futuro, a outra não é afetada.
class RenovarToken(MainBaseModel):
    refresh_token: str

class EncerrarSessao(MainBaseModel):
    refresh_token: str



    
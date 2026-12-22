# Autenticação: criar o access token (JWT), criar o refresh token e descobrir quem é o usuário a partir do token
# (get_current_user). O JWT vem do python-jose (pacote 'jose').
from jose import jwt    
from fastapi import Depends, HTTPException
from fastapi.security import OAuth2PasswordBearer
from app.core.config import settings
from app.modules.users.models.user import Token
from app.modules.users.models.user_db import User
from app.core.database import db
from datetime import datetime, timezone, timedelta
from app.modules.users.models.refresh_token import RefreshToken
from app.modules.users.services.tokens import gerar_token

# Diz ao FastAPI que o token vem no cabeçalho 'Authorization: Bearer ...' e já devolve 401 se ele não vier.
# O tokenUrl serve para o botão 'Authorize' do /docs saber onde fazer o login.
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/users/login")

# A SECRET_KEY assina os JWT: quem tiver essa chave consegue fabricar tokens válidos, por isso ela vem do .env.
# HS256 = assinatura simétrica (a mesma chave assina e confere).
secret_key = settings.SECRET_KEY
algorithm = "HS256"
# Access token curto (60 min) e refresh token longo (7 dias). Se um access token vazar, ele vale pouco tempo.
# O refresh token fica registrado no banco, então pode ser revogado no logout, coisa que não dá para fazer com um JWT.
token_expiration_minutes = 60
DIAS_REFRESH_TOKEN = 7

# Gera o JWT com só duas informações: sub (id do usuário) e exp (validade). O jwt.decode recusa sozinho
# um token com exp vencido. Obs: a função altera o próprio dicionário recebido (coloca o exp dentro dele).
def create_access_token(token_data: dict):
    expire_date = datetime.now(timezone.utc) + timedelta(minutes=token_expiration_minutes)
    token_data["exp"] = expire_date
    return jwt.encode(claims=token_data, key=secret_key, algorithm=algorithm)

async def criar_refresh_token(user_id: str) -> str:
    # o puro vai para o usuário.
    # o hash vai para o banco.
    token_puro, token_hash = gerar_token()
    refresh = RefreshToken( # Monta o documento com os 3 campos obrigatórios do model.
        user_id=user_id,
        token_hash=token_hash,
        expira_em=datetime.now(timezone.utc) + timedelta(days=DIAS_REFRESH_TOKEN),
    )
    await db.save(refresh)
    return token_puro # Devolve só o código puro. O hash já cumpriu seu papel: ficou no banco

# Dependência das rotas protegidas: Depends(get_current_user). Confere a assinatura e a validade do JWT,
# pega o id no 'sub' e busca o usuário no banco. Qualquer falha vira 401 com a mesma mensagem, para não dar pistas.
async def get_current_user(token: str = Depends(oauth2_scheme)):
    try:
        payload = jwt.decode(token, secret_key, algorithms=[algorithm])
        user_id: str = payload.get("sub")
        if user_id is None:
            raise HTTPException(status_code=401, detail="Token inválido")
        token_data = Token(sub=user_id)
    # O jwt.JWTError cobre assinatura errada, token malformado e token expirado (o erro de expirado é um tipo de JWTError).
    except jwt.JWTError:
        raise HTTPException(status_code=401, detail="Token inválido")

    # Busca no banco mesmo com o token válido: se o usuário foi apagado depois do login, o token dele para de funcionar.
    user_db = await db.find_one(Model=User, query=User.id == token_data.sub)
    if user_db is None:
        raise HTTPException(status_code=401, detail="Token inválido")
    return user_db

# async def criar_refresh_token(user_id: str) -> str:
#    É async porque salva no banco (e salvar precisa de await).
#    Ela recebe o id do usuário: o token precisa saber de quem é.
#   O -> str avisa que a função devolve um texto: o código puro.
# token_puro, token_hash = gerar_token(): é o mesmo gerar_token do forgot e do cadastro. O par de sempre:
#    o puro vai para o usuário;
#    o hash vai para o banco.
# refresh = RefreshToken(...): monta o documento com os 3 campos obrigatórios do model. O revogado_em não aparece porque já começa como None (o token nasce ativo).
# expira_em=... + timedelta(days=DIAS_REFRESH_TOKEN): é a mesma conta de "agora + prazo" do reset. A diferença é que agora usa days= no lugar de minutes= ou hours=.
# await db.save(refresh): grava no Mongo, na coleção refresh_tokens.
# return token_puro: devolve só o código puro. O hash já cumpriu seu papel: ficou no banco.

# Atenção: esta função está definida duas vezes neste arquivo (aqui e lá em cima). O Python fica com a última definição.
# Como as duas são iguais, funciona, mas uma delas pode ser apagada.
async def criar_refresh_token(user_id: str) -> str:
    token_puro, token_hash = gerar_token()
    refresh = RefreshToken(
        user_id=user_id,
        token_hash=token_hash,
        expira_em=datetime.now(timezone.utc) + timedelta(days=DIAS_REFRESH_TOKEN),
    )
    await db.save(refresh)
    return token_puro
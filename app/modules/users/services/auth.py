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

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/users/login")

secret_key = settings.SECRET_KEY
algorithm = "HS256"
token_expiration_minutes = 60
DIAS_REFRESH_TOKEN = 7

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

async def get_current_user(token: str = Depends(oauth2_scheme)):
    try:
        payload = jwt.decode(token, secret_key, algorithms=[algorithm])
        user_id: str = payload.get("sub")
        if user_id is None:
            raise HTTPException(status_code=401, detail="Token inválido")
        token_data = Token(sub=user_id)
    except jwt.JWTError:
        raise HTTPException(status_code=401, detail="Token inválido")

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

async def criar_refresh_token(user_id: str) -> str:
    token_puro, token_hash = gerar_token()
    refresh = RefreshToken(
        user_id=user_id,
        token_hash=token_hash,
        expira_em=datetime.now(timezone.utc) + timedelta(days=DIAS_REFRESH_TOKEN),
    )
    await db.save(refresh)
    return token_puro
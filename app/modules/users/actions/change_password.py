from app.modules.users.models.user_db import User
from app.modules.users.services.passwords import verify_password
from app.modules.users.services.passwords import hash_password
from fastapi import HTTPException 
from app.core.database import db

# Troca de senha da usuária logada (o user já vem do get_current_user, no router).
# Confere a senha atual antes de trocar: só o token, sem a senha, não basta para tomar a conta.
async def change_password(dados, user):
    if not verify_password(dados.senha_atual, user.password):
        # 400 (e não 401): o token é válido, a pessoa está autenticada; o que está errado é um dado enviado no body.
        raise HTTPException(status_code=400, detail="Senha atual incorreta")
    # Salva só o hash da nova senha. A regra de senha forte já foi checada no model PasswordChange.
    # Obs: os refresh tokens que já existiam continuam valendo depois da troca (as outras sessões não são encerradas).
    user.password = hash_password(dados.nova_senha)
    await db.save(user)





from app.modules.users.models.user import SignUp, Login, Token
from app.core.database import db
from app.modules.users.services.passwords import hash_password, verify_password
from app.modules.users.services.passwords import create_access_token

async def create_user(user: SignUp):
    user.password = hash_password(password=user.password)
    await db.save(user)

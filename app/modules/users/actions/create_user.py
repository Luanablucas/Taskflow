from app.modules.users.models.user import SignUp
from app.core.database import db
from app.modules.users.services.passwords import hash_password

async def create_user(user: SignUp):
    user.password = hash_password(password=user.password)
    await db.save(user)

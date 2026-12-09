from fastapi import APIRouter, status
from app.modules.users.actions.create_user import create_user
from app.modules.users.actions.login import login
from app.modules.users.models.user import SignUp, Login, RegisterMessage

router = APIRouter() 

@router.post("/", name="Criar Usuário", status_code=status.HTTP_201_CREATED, response_model=RegisterMessage)
async def create_user_router(user: SignUp):
    return await create_user(signup_user=user)

@router.post("/login", name="Login", status_code=status.HTTP_200_OK)
async def login_router(user: Login):
    return await login(user=user)

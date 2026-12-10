from fastapi import APIRouter, status, Depends
from app.modules.users.actions.create_user import create_user
from app.modules.users.actions.login import login
from app.modules.users.models.user import SignUp,RegisterMessage, AuthMessage, UserResponse
from app.modules.users.services.auth import get_current_user
from fastapi.security import OAuth2PasswordRequestForm

router = APIRouter() 

@router.post("/", name="Criar Usuário", status_code=status.HTTP_201_CREATED, response_model=RegisterMessage)
async def create_user_router(user: SignUp):
    return await create_user(signup_user=user)

@router.post("/login", name="Login", status_code=status.HTTP_200_OK, response_model=AuthMessage)
async def login_router(form: OAuth2PasswordRequestForm = Depends()):
    return await login(form=form)

@router.get("/me", name="Obter Usuário Atual", status_code=status.HTTP_200_OK, response_model=UserResponse)
async def get_current_user_router(current_user = Depends(get_current_user)):
    return current_user
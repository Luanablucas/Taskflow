from fastapi import APIRouter, status, Depends
from app.modules.users.actions.create_user import create_user
from app.modules.users.actions.login import login
from app.modules.users.models.user import SignUp,RegisterMessage, AuthMessage, UserResponse, PasswordChange, EsqueciSenha, RedefinirSenha, VerificarEmail, RenovarToken, EncerrarSessao
from app.modules.users.services.auth import get_current_user
from fastapi.security import OAuth2PasswordRequestForm
from app.modules.users.actions.verify_email import verify_email
from app.modules.users.actions.change_password import change_password
from app.modules.users.actions.forgot_password import forgot_password
from app.modules.users.actions.reset_password import reset_password
from app.modules.users.actions.renovar_token import renovar_token
from app.modules.users.actions.logout import logout
from app.modules.users.services.rate_limit import limitar 

router = APIRouter() 

@router.post("/", name="Criar Usuário", status_code=status.HTTP_201_CREATED, response_model=RegisterMessage, dependencies=[Depends(limitar("cadastro", maximo=5, segundos=3600))])
async def create_user_router(user: SignUp):
    return await create_user(signup_user=user)

@router.post("/login", name="Login", status_code=status.HTTP_200_OK, response_model=AuthMessage, dependencies=[Depends(limitar("login", maximo=20, segundos=60))])
async def login_router(form: OAuth2PasswordRequestForm = Depends()):
    return await login(form=form)

@router.get("/me", name="Obter Usuário Atual", status_code=status.HTTP_200_OK, response_model=UserResponse)
async def get_current_user_router(current_user = Depends(get_current_user)):
    return current_user

@router.post("/me/change-password", name="Trocar Senha", status_code=status.HTTP_204_NO_CONTENT)
async def change_password_router(dados: PasswordChange, user = Depends(get_current_user)):
    await change_password(dados=dados, user=user)

@router.post("/forgot-password", name="Esqueci a Senha", status_code=status.HTTP_202_ACCEPTED, dependencies=[Depends(limitar("forgot_password", maximo=5, segundos=900))])
async def forgot_password_router(dados: EsqueciSenha):
    await forgot_password(dados=dados)
    return {"message": "Se o e-mail estiver cadastrado, enviaremos as instruções"}

@router.post("/reset-password", name="Resetar a Senha", status_code=status.HTTP_204_NO_CONTENT, dependencies=[Depends(limitar("reset_password", maximo=10, segundos=900))])
async def reset_password_router(dados: RedefinirSenha):
    return await reset_password(dados=dados)

@router.post("/verify-email", name="Verificar E-mail", status_code=status.HTTP_204_NO_CONTENT, dependencies=[Depends(limitar("verify_email", maximo=10, segundos=900))])
async def verify_email_router(dados: VerificarEmail):
    return await verify_email(dados=dados)

@router.post("/refresh", name="Refresh Token", status_code=status.HTTP_200_OK, response_model=AuthMessage,  dependencies=[Depends(limitar("refresh", maximo=20, segundos=60))])
async def refresh_router(dados: RenovarToken):
    return await renovar_token(dados=dados)

@router.post("/logout", name="Logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout_router(dados: EncerrarSessao):
    return await logout(dados=dados)

@router.post("/login", name="Login", status_code=status.HTTP_200_OK, response_model=AuthMessage, dependencies=[Depends(limitar("login", maximo=10, segundos=60))])
async def login_router(form: OAuth2PasswordRequestForm = Depends()):
    return await login(form=form)
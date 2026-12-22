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

# Router do módulo de usuários. As rotas só recebem os dados, chamam a action e devolvem o resultado;
# a regra de negócio fica nas actions (uma por arquivo). O prefixo /users é colocado no main.py.
router = APIRouter() 

# Rate limit: dependencies=[Depends(limitar(...))] roda a checagem antes da rota, sem passar nada para a função
# (a rota não precisa de nenhum valor de volta). Cada rota tem o seu nome, então cada uma tem o seu contador por IP.
# Cadastro: 5 por hora por IP.
@router.post("/", name="Criar Usuário", status_code=status.HTTP_201_CREATED, response_model=RegisterMessage, dependencies=[Depends(limitar("cadastro", maximo=5, segundos=3600))])
async def create_user_router(user: SignUp):
    return await create_user(signup_user=user)

# Login: 20 por minuto por IP. Além disso, cada conta tem o bloqueio de 5 senhas erradas (actions/login.py).
# Depends() vazio: o FastAPI lê os campos username e password do formulário.
@router.post("/login", name="Login", status_code=status.HTTP_200_OK, response_model=AuthMessage, dependencies=[Depends(limitar("login", maximo=20, segundos=60))])
async def login_router(form: OAuth2PasswordRequestForm = Depends()):
    return await login(form=form)

# Rota protegida: o get_current_user lê o JWT e devolve o usuário do banco.
# O response_model=UserResponse filtra os campos, então a senha (hash) nunca sai na resposta.
@router.get("/me", name="Obter Usuário Atual", status_code=status.HTTP_200_OK, response_model=UserResponse)
async def get_current_user_router(current_user = Depends(get_current_user)):
    return current_user

# 204: deu certo e não há nada para devolver.
@router.post("/me/change-password", name="Trocar Senha", status_code=status.HTTP_204_NO_CONTENT)
async def change_password_router(dados: PasswordChange, user = Depends(get_current_user)):
    await change_password(dados=dados, user=user)

# Sempre 202 com a mesma mensagem, exista o e-mail ou não (não revela quem tem conta).
# 5 pedidos a cada 15 min por IP, para a rota não ser usada para encher a caixa de alguém de e-mails.
@router.post("/forgot-password", name="Esqueci a Senha", status_code=status.HTTP_202_ACCEPTED, dependencies=[Depends(limitar("forgot_password", maximo=5, segundos=900))])
async def forgot_password_router(dados: EsqueciSenha):
    await forgot_password(dados=dados)
    return {"message": "Se o e-mail estiver cadastrado, enviaremos as instruções"}

# 10 tentativas a cada 15 min por IP: dificulta ficar tentando adivinhar códigos.
@router.post("/reset-password", name="Resetar a Senha", status_code=status.HTTP_204_NO_CONTENT, dependencies=[Depends(limitar("reset_password", maximo=10, segundos=900))])
async def reset_password_router(dados: RedefinirSenha):
    return await reset_password(dados=dados)

# 10 tentativas a cada 15 min por IP, igual ao reset.
@router.post("/verify-email", name="Verificar E-mail", status_code=status.HTTP_204_NO_CONTENT, dependencies=[Depends(limitar("verify_email", maximo=10, segundos=900))])
async def verify_email_router(dados: VerificarEmail):
    return await verify_email(dados=dados)

# 20 por minuto por IP.
@router.post("/refresh", name="Refresh Token", status_code=status.HTTP_200_OK, response_model=AuthMessage,  dependencies=[Depends(limitar("refresh", maximo=20, segundos=60))])
async def refresh_router(dados: RenovarToken):
    return await renovar_token(dados=dados)

# Logout: sempre 204, mesmo com token inválido ou já revogado (idempotente).
# Não exige o access token: basta o refresh token que será revogado.
@router.post("/logout", name="Logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout_router(dados: EncerrarSessao):
    return await logout(dados=dados)

# Atenção: esta rota /login está repetida (a primeira fica lá em cima). O FastAPI usa a primeira rota que combina,
# então esta nunca é chamada e o limite que vale é o de 20 por minuto.
@router.post("/login", name="Login", status_code=status.HTTP_200_OK, response_model=AuthMessage, dependencies=[Depends(limitar("login", maximo=10, segundos=60))])
async def login_router(form: OAuth2PasswordRequestForm = Depends()):
    return await login(form=form)
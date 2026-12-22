import os 
os.environ["DB_NAME"] = "taskflow_test"  # Define a variável de ambiente TESTING como "1" para indicar que estamos em um ambiente de teste

import pytest
import pytest_asyncio
from httpx import AsyncClient, ASGITransport
from app.main import app
from app.core.database import db
from app.modules.users.models.user_db import User
from app.modules.tasks.models.task import Task
from app.modules.users.models.password_reset import PasswordReset
from app.modules.users.models.email_verification import EmailVerification
from app.modules.users.models.refresh_token import RefreshToken
from app.modules.users.models.rate_limit import RateLimit

@pytest_asyncio.fixture
async def client():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client

@pytest_asyncio.fixture
async def drop_users():
    await db._db[User._collection].drop()
    await db._db[EmailVerification._collection].drop()
    await db._db[RefreshToken._collection].drop()
    yield
    await db._db[User._collection].drop()
    await db._db[EmailVerification._collection].drop()
    await db._db[RefreshToken._collection].drop()

async def criar_usuario_e_logar(client, email: str, password: str):
    # Cria um usuário
    user_data = {"email": email, "password": password, "name": "Teste", "phone": "11999999999"}
    response = await client.post("/users/", json=user_data)
    assert response.status_code == 201

    # Faz login com o usuário criado
    login_data = {"username": email, "password": password}
    response = await client.post("/users/login", data=login_data)
    assert response.status_code == 200

    # Retorna o token de acesso
    return response.json()["access_token"]

@pytest_asyncio.fixture
async def headers_a(client, drop_users):
    email = "teste@example.com"
    password = "SenhaForte1"
    token = await criar_usuario_e_logar(client, email=email, password=password)
    return {"Authorization": f"Bearer {token}"}

@pytest_asyncio.fixture
async def headers_b(client, drop_users):
    email = "teste2@example.com"
    password = "SenhaForte2"
    token = await criar_usuario_e_logar(client, email=email, password=password)
    return {"Authorization": f"Bearer {token}"}

@pytest_asyncio.fixture
async def drop_tasks():
    await db._db[Task._collection].drop()
    yield
    await db._db[Task._collection].drop()

@pytest_asyncio.fixture
async def drop_resets():
    await db._db[PasswordReset._collection].drop()
    yield
    await db._db[PasswordReset._collection].drop()

@pytest.fixture
def emails_enviados(monkeypatch):
    enviados = []

    def enviar_email_falso(para, assunto, corpo):
        enviados.append({"para": para, "assunto": assunto, "corpo": corpo})

    monkeypatch.setattr(
    "app.modules.users.actions.forgot_password.enviar_email",
    enviar_email_falso, 
    )
    return enviados

@pytest.fixture(autouse=True)
def emails_verificacao(monkeypatch):
    enviados = []

    def enviar_email_falso(para, assunto, corpo):
        enviados.append({"para": para, "assunto": assunto, "corpo": corpo})

    monkeypatch.setattr(
        "app.modules.users.actions.create_user.enviar_email",
        enviar_email_falso,
    )
    return enviados

@pytest_asyncio.fixture(autouse=True)
async def limpar_rate_limit():
    await db._db[RateLimit._collection].drop()
    yield

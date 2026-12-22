# conftest.py é um arquivo especial do pytest: tudo que está aqui (principalmente as fixtures)
# fica disponível para todos os testes desta pasta, sem precisar importar nada.
# Fixture = uma "preparação" que o pytest roda antes do teste e entrega pronta para ele.
# O teste só pede pelo nome no parâmetro (ex.: async def test_x(client, headers_a)).
import os 
# O DB_NAME precisa ser definido ANTES de importar o app (o "from app.main import app" lá embaixo).
# Ao importar o app, as configurações (Settings, em core/config.py) são lidas uma única vez; como a
# variável de ambiente já está como "taskflow_test", todo o código passa a usar o banco de testes.
# Assim os testes podem apagar coleções à vontade sem nunca tocar no banco de verdade.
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

# --- Cliente HTTP ---
# O client faz requisições para a API como o /docs ou um front-end fariam, mas sem subir servidor.
# O ASGITransport liga o AsyncClient (do httpx) direto no objeto app: a requisição é entregue ao
# FastAPI dentro do próprio processo do Python, sem rede e sem precisar rodar o uvicorn.
# O base_url "http://test" é só um endereço de mentira: o httpx exige um, mas ele nunca é acessado.
# @pytest_asyncio.fixture (e não @pytest.fixture) porque a fixture é async.
@pytest_asyncio.fixture
async def client():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # O yield entrega o client para o teste; quando o teste acaba, o "async with" fecha o client.
        yield client

# --- Limpeza do banco (isolamento entre testes) ---
# Cada teste precisa começar com o banco vazio, senão um teste "enxerga" o que o outro criou
# (ex.: o cadastro daria 409 porque o e-mail sobrou de um teste anterior).
# Tudo antes do yield roda ANTES do teste; tudo depois do yield roda DEPOIS do teste.
# Por isso o drop aparece duas vezes: limpa ao começar (caso um teste anterior tenha quebrado no meio)
# e limpa ao terminar (para não deixar lixo). O drop() apaga a coleção inteira.
# Junto com os usuários vão as coleções ligadas a eles: códigos de verificação de e-mail e refresh tokens.
@pytest_asyncio.fixture
async def drop_users():
    await db._db[User._collection].drop()
    await db._db[EmailVerification._collection].drop()
    await db._db[RefreshToken._collection].drop()
    yield
    await db._db[User._collection].drop()
    await db._db[EmailVerification._collection].drop()
    await db._db[RefreshToken._collection].drop()

# Função auxiliar comum (não é fixture e não começa com test_, então o pytest não a roda sozinho).
# Cadastra um usuário, faz login e devolve o access token. As fixtures headers_a e headers_b usam ela.
# O login usa data= (formulário) e não json=, porque a rota de login usa o OAuth2PasswordRequestForm,
# que recebe "username" e "password" como formulário (é o padrão OAuth2).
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

# --- Usuários prontos para os testes ---
# headers_a e headers_b criam dois usuários diferentes (A e B), já logados, e devolvem o cabeçalho
# Authorization pronto para usar: client.get(..., headers=headers_a).
# Ter dois usuários é o que permite testar isolamento (B não vê as tarefas de A)
# e compartilhamento (A compartilha uma tarefa com B).
# Elas dependem do drop_users, então a coleção de usuários já começa limpa.
# Os e-mails e senhas daqui são os que os testes usam depois (ex.: "teste@example.com" / "SenhaForte1").
@pytest_asyncio.fixture
async def headers_a(client, drop_users):
    email = "teste@example.com"
    password = "SenhaForte1"
    token = await criar_usuario_e_logar(client, email=email, password=password)
    # "Bearer <token>" é o formato padrão do cabeçalho de autenticação com JWT.
    return {"Authorization": f"Bearer {token}"}

@pytest_asyncio.fixture
async def headers_b(client, drop_users):
    email = "teste2@example.com"
    password = "SenhaForte2"
    token = await criar_usuario_e_logar(client, email=email, password=password)
    return {"Authorization": f"Bearer {token}"}

# Mesma ideia do drop_users, para a coleção de tarefas.
@pytest_asyncio.fixture
async def drop_tasks():
    await db._db[Task._collection].drop()
    yield
    await db._db[Task._collection].drop()

# Mesma ideia, para os pedidos de redefinição de senha (forgot/reset password).
@pytest_asyncio.fixture
async def drop_resets():
    await db._db[PasswordReset._collection].drop()
    yield
    await db._db[PasswordReset._collection].drop()

# --- E-mails falsos ---
# Nos testes não queremos mandar e-mail de verdade (seria lento e precisaria de um servidor SMTP).
# O monkeypatch troca, só durante o teste, a função enviar_email por uma falsa que apenas guarda
# o e-mail numa lista. O teste recebe essa lista e pode ler o e-mail "enviado" (ex.: pegar o código).
# Detalhe importante: o caminho do setattr é o módulo onde a função é USADA (actions.forgot_password),
# e não onde ela foi criada (core.email). O forgot_password faz "from app.core.email import enviar_email",
# então ele guarda a própria referência para a função; trocar em core.email não mudaria essa referência.
# Ao fim do teste, o monkeypatch desfaz a troca sozinho.
@pytest.fixture
def emails_enviados(monkeypatch):
    enviados = []

    # Mesmos parâmetros da função verdadeira (para, assunto, corpo), assim o código do app nem percebe a troca.
    def enviar_email_falso(para, assunto, corpo):
        enviados.append({"para": para, "assunto": assunto, "corpo": corpo})

    monkeypatch.setattr(
    "app.modules.users.actions.forgot_password.enviar_email",
    enviar_email_falso, 
    )
    return enviados

# Mesma ideia, mas para o e-mail de verificação enviado no cadastro (actions.create_user).
# autouse=True faz essa fixture rodar em TODOS os testes, mesmo sem ser pedida: todo teste que
# cadastra alguém (inclusive pelas fixtures headers_a/headers_b) mandaria um e-mail de verdade.
# Quem precisa ler o código de verificação pede por ela pelo nome e recebe a mesma lista.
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

# --- Rate limit ---
# O rate limit conta pedidos por IP numa janela de tempo (ex.: 20 logins por minuto).
# Nos testes, TODAS as requisições vêm do mesmo IP (127.0.0.1) e a suíte inteira roda em poucos
# segundos, então os contadores iriam se somando de um teste para o outro e, lá pelo meio, as rotas
# começariam a responder 429. Por isso, com autouse=True, os contadores são apagados antes de cada teste.
@pytest_asyncio.fixture(autouse=True)
async def limpar_rate_limit():
    await db._db[RateLimit._collection].drop()
    # Nada depois do yield: basta cada teste começar com os contadores zerados.
    yield

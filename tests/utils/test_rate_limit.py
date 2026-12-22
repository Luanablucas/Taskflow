# Testes do rate limit (limite de pedidos por IP numa janela de tempo).
# Lembrete: todas as requisições dos testes vêm do IP 127.0.0.1, e a fixture limpar_rate_limit
# (conftest) zera os contadores antes de cada teste.
import pytest
from datetime import datetime, timedelta, timezone
from app.core.database import db
from app.modules.users.models.rate_limit import RateLimit

# Login com um e-mail que NÃO existe, de propósito. O bloqueio de conta (423) é por conta: conta os
# erros de um usuário. O rate limit é por IP. Com um usuário real, a conta seria bloqueada no 5º erro e
# os 423 atrapalhariam o teste. Sem conta, não há o que bloquear: todo erro é 401 e só o rate limit entra em jogo.
LOGIN_INVALIDO = {"username": "ninguem@example.com", "password": "SenhaErrada1"}

#Faz os 20 logins permitidos no minuto. Todos falham com 401 (o e-mail não existe),
#mas todos contam para o rate limit.
async def esgotar_login(client):
    for _ in range(20):
        response = await client.post("/users/login", data=LOGIN_INVALIDO)
        assert response.status_code == 401

# O 21º login no mesmo minuto dá 429, com o cabeçalho Retry-After dizendo quantos segundos esperar (de 1 a 60).
@pytest.mark.asyncio
async def test_login_acima_do_limite_retorna_429(client, drop_users):
    await esgotar_login(client)

    response = await client.post("/users/login", data=LOGIN_INVALIDO)
    assert response.status_code == 429
    assert 0 < int(response.headers["Retry-After"]) <= 60


# Cada rota tem seu próprio contador (a chave é "rota:ip"): esgotar o login não bloqueia o /refresh.
# O 401 aqui é esperado (o token é inventado); o que importa é que NÃO veio 429.
@pytest.mark.asyncio
async def test_limite_de_uma_rota_nao_bloqueia_outra(client, drop_users):
    await esgotar_login(client)

    response = await client.post("/users/refresh", json={"refresh_token": "token-inventado"})
    assert response.status_code == 401

# Em vez de esperar 1 minuto de verdade, o teste muda o expira_em do contador para o passado.
# O próximo pedido encontra a janela vencida, o contador recomeça e o login volta a dar 401 (e não 429).
@pytest.mark.asyncio
async def test_janela_vencida_libera_de_novo(client, drop_users):
    await esgotar_login(client)

    # Simula a passagem do tempo: empurra o fim da janela para 1 segundo atrás.
    registro = await db.find_one(Model=RateLimit, query=RateLimit.chave == "login:127.0.0.1")
    registro.expira_em = datetime.now(timezone.utc) - timedelta(seconds=1)
    await db.save(registro)

    response = await client.post("/users/login", data=LOGIN_INVALIDO)
    assert response.status_code == 401


# O cadastro tem um limite mais apertado (5 por hora por IP): o 6º cadastro dá 429.
# Os e-mails são todos diferentes para que o 409 de e-mail repetido não atrapalhe.
@pytest.mark.asyncio
async def test_cadastro_acima_do_limite_retorna_429(client, drop_users):
    for i in range(5):
        dados = {"email": f"pessoa{i}@example.com", "password": "SenhaForte1", "name": "Teste", "phone": "11999999999"}
        response = await client.post("/users/", json=dados)
        assert response.status_code == 201

    dados = {"email": "pessoa5@example.com", "password": "SenhaForte1", "name": "Teste", "phone": "11999999999"}
    response = await client.post("/users/", json=dados)
    assert response.status_code == 429

    
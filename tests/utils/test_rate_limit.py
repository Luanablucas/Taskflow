import pytest
from datetime import datetime, timedelta, timezone
from app.core.database import db
from app.modules.users.models.rate_limit import RateLimit

LOGIN_INVALIDO = {"username": "ninguem@example.com", "password": "SenhaErrada1"}

#Faz os 20 logins permitidos no minuto. Todos falham com 401 (o e-mail não existe),
#mas todos contam para o rate limit.
async def esgotar_login(client):
    for _ in range(20):
        response = await client.post("/users/login", data=LOGIN_INVALIDO)
        assert response.status_code == 401

@pytest.mark.asyncio
async def test_login_acima_do_limite_retorna_429(client, drop_users):
    await esgotar_login(client)

    response = await client.post("/users/login", data=LOGIN_INVALIDO)
    assert response.status_code == 429
    assert 0 < int(response.headers["Retry-After"]) <= 60


@pytest.mark.asyncio
async def test_limite_de_uma_rota_nao_bloqueia_outra(client, drop_users):
    await esgotar_login(client)

    response = await client.post("/users/refresh", json={"refresh_token": "token-inventado"})
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_janela_vencida_libera_de_novo(client, drop_users):
    await esgotar_login(client)

    # Simula a passagem do tempo: empurra o fim da janela para 1 segundo atrás.
    registro = await db.find_one(Model=RateLimit, query=RateLimit.chave == "login:127.0.0.1")
    registro.expira_em = datetime.now(timezone.utc) - timedelta(seconds=1)
    await db.save(registro)

    response = await client.post("/users/login", data=LOGIN_INVALIDO)
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_cadastro_acima_do_limite_retorna_429(client, drop_users):
    for i in range(5):
        dados = {"email": f"pessoa{i}@example.com", "password": "SenhaForte1", "name": "Teste", "phone": "11999999999"}
        response = await client.post("/users/", json=dados)
        assert response.status_code == 201

    dados = {"email": "pessoa5@example.com", "password": "SenhaForte1", "name": "Teste", "phone": "11999999999"}
    response = await client.post("/users/", json=dados)
    assert response.status_code == 429
    assert response.status_code == 429

    
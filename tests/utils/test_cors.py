# Testes do CORS: o navegador só deixa um site (front-end) de outra origem chamar a API se ela
# responder com o cabeçalho access-control-allow-origin para aquela origem.
# Antes da requisição de verdade, o navegador manda um OPTIONS (o "preflight") perguntando se pode;
# é isso que o client.options simula aqui. As origens permitidas ficam em CORS_ORIGINS (core/config.py).
import pytest

# Origem configurada (localhost:3000, o front-end): a resposta devolve essa origem no cabeçalho.
@pytest.mark.asyncio
async def test_cors_permite_origem_configurada(client):
    response = await client.options(
        "/tasks/",
        headers={"Origin": "http://localhost:3000", "Access-Control-Request-Method": "GET"},
    )
    assert response.headers.get("access-control-allow-origin") == "http://localhost:3000"


# Origem desconhecida: o cabeçalho não vem. Quem bloqueia de fato é o navegador, ao não encontrar o cabeçalho.
@pytest.mark.asyncio
async def test_cors_bloqueia_origem_desconhecida(client):
    response = await client.options(
        "/tasks/",
        headers={"Origin": "http://site-do-mal.com", "Access-Control-Request-Method": "GET"},
    )
    assert response.headers.get("access-control-allow-origin") is None
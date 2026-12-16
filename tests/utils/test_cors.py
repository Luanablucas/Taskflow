import pytest

@pytest.mark.asyncio
async def test_cors_permite_origem_configurada(client):
    response = await client.options(
        "/tasks/",
        headers={"Origin": "http://localhost:3000", "Access-Control-Request-Method": "GET"},
    )
    assert response.headers.get("access-control-allow-origin") == "http://localhost:3000"


@pytest.mark.asyncio
async def test_cors_bloqueia_origem_desconhecida(client):
    response = await client.options(
        "/tasks/",
        headers={"Origin": "http://site-do-mal.com", "Access-Control-Request-Method": "GET"},
    )
    assert response.headers.get("access-control-allow-origin") is None
import pytest

@pytest.mark.asyncio #avisa ao pytest que esse teste é async.
async def test_cadastro_valido_retorna_201(client, drop_users):
    # client, drop_users: o pytest vê esses nomes, encontra as fixtures com os mesmos nomes no conftest.py, roda cada uma e entrega o resultado. Você não chama as fixtures: só pede por elas.
    body = {
        "name": "Teste",
        "phone": "11999999999",
        "email": "teste@email.com",
        "password": "SenhaForte1",
    }
    response = await client.post("/users/", json=body)
    # await client.post(...) faz um POST, igual ao /docs. O json=body é o corpo da requisição.
    assert response.status_code == 201
    # é o status que voltou.

@pytest.mark.asyncio
async def test_email_duplicado_retorna_409(client, drop_users):
    body = {
        "name": "Teste",
        "phone": "11999999999",
        "email": "teste@email.com",
        "password": "SenhaForte1",
    }
    response = await client.post("/users/", json=body)
    assert response.status_code == 201

    # Tenta cadastrar o mesmo usuário novamente
    response = await client.post("/users/", json=body)
    assert response.status_code == 409

@pytest.mark.asyncio
async def test_senha_fraca_retorna_422(client, drop_users):
    body = {
        "name": "Teste",
        "phone": "11999999999",
        "email": "teste@email.com",
        "password": "senha",  # Senha fraca 
    }
    response = await client.post("/users/", json=body)
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_login_valido_retorna_200(client, drop_users):
    # Primeiro, cria um usuário válido
    body = {
        "name": "Teste",
        "phone": "11999999999",
        "email": "teste@email.com",
        "password": "SenhaForte1",
    }
    response = await client.post("/users/", json=body)
    assert response.status_code == 201

    # Tenta fazer login com as credenciais válidas
    login_body = {
        "username": "teste@email.com",
        "password": "SenhaForte1",
    }
    response = await client.post("/users/login", data=login_body)
    assert response.status_code == 200

@pytest.mark.asyncio
async def test_login_invalido_retorna_401(client, drop_users):
    # Primeiro, cria um usuário válido
    body = {
        "name": "Teste",
        "phone": "11999999999",
        "email": "teste@email.com",
        "password": "SenhaForte1",
    }
    response = await client.post("/users/", json=body)
    assert response.status_code == 201

    # Tenta fazer login com credenciais inválidas
    login_body = {
        "username": "teste@email.com",
        "password": "Senha",
    }
    response = await client.post("/users/login", data=login_body)
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_email_sem_cadastro_retorna_401(client, drop_users):
    # Tenta fazer login com um email que não foi cadastrado
    login_body = {
        "username": "naocadastrado@email.com",
        "password": "SenhaForte1",
    }
    response = await client.post("/users/login", data=login_body)
    assert response.status_code == 401

@pytest.mark.asyncio
async def test_trocar_senha_retorna_204(client, headers_a):
    body = {"senha_atual": "SenhaForte1", "nova_senha": "NovaSenha1"}
    response = await client.post("/users/me/change-password", json=body, headers=headers_a)
    assert response.status_code == 204

    # Prova que a senha nova funciona de verdade no login
    login_data = {"username": "teste@example.com", "password": "NovaSenha1"}
    response = await client.post("/users/login", data=login_data)
    assert response.status_code == 200


@pytest.mark.asyncio
async def test_trocar_senha_com_senha_atual_errada_retorna_400(client, headers_a):
    body = {"senha_atual": "Errada123", "nova_senha": "NovaSenha1"}
    response = await client.post("/users/me/change-password", json=body, headers=headers_a)
    assert response.status_code == 400


@pytest.mark.asyncio
async def test_trocar_senha_fraca_retorna_422(client, headers_a):
    body = {"senha_atual": "SenhaForte1", "nova_senha": "fraca"}
    response = await client.post("/users/me/change-password", json=body, headers=headers_a)
    assert response.status_code == 422
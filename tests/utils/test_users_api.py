import pytest
import logging
from datetime import datetime, timedelta, timezone
from app.core.database import db
from app.modules.users.models.password_reset import PasswordReset
from app.modules.users.models.email_verification import EmailVerification
from app.modules.users.models.refresh_token import RefreshToken
from app.modules.users.services.tokens import calcular_hash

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

async def pedir_reset(client, emails_enviados):
    await client.post("/users/forgot-password", json={"email": "teste@example.com"})
    corpo = emails_enviados[0]["corpo"]
    return corpo.split(": ")[1].split("\n")[0]


@pytest.mark.asyncio
async def test_forgot_password_envia_email(client, headers_a, drop_resets, emails_enviados):
    response = await client.post("/users/forgot-password", json={"email": "teste@example.com"})
    assert response.status_code == 202
    assert len(emails_enviados) == 1
    assert emails_enviados[0]["para"] == "teste@example.com"


@pytest.mark.asyncio
async def test_forgot_password_email_inexistente_retorna_202_sem_email(client, drop_users, drop_resets, emails_enviados):
    response = await client.post("/users/forgot-password", json={"email": "ninguem@example.com"})
    assert response.status_code == 202
    assert emails_enviados == []


@pytest.mark.asyncio
async def test_reset_password_valido_troca_a_senha(client, headers_a, drop_resets, emails_enviados):
    token = await pedir_reset(client, emails_enviados)

    response = await client.post("/users/reset-password", json={"token": token, "nova_senha": "NovaSenha1"})
    assert response.status_code == 204

    response = await client.post("/users/login", data={"username": "teste@example.com", "password": "NovaSenha1"})
    assert response.status_code == 200


@pytest.mark.asyncio
async def test_reset_password_token_invalido_retorna_400(client, headers_a, drop_resets):
    response = await client.post("/users/reset-password", json={"token": "token-falso", "nova_senha": "NovaSenha1"})
    assert response.status_code == 400


@pytest.mark.asyncio
async def test_reset_password_token_usado_retorna_400(client, headers_a, drop_resets, emails_enviados):
    token = await pedir_reset(client, emails_enviados)
    await client.post("/users/reset-password", json={"token": token, "nova_senha": "NovaSenha1"})

    response = await client.post("/users/reset-password", json={"token": token, "nova_senha": "OutraSenha1"})
    assert response.status_code == 400


@pytest.mark.asyncio
async def test_reset_password_token_expirado_retorna_400(client, headers_a, drop_resets, emails_enviados):
    token = await pedir_reset(client, emails_enviados)

    passado = datetime.now(timezone.utc) - timedelta(minutes=1)
    await db._db[PasswordReset._collection].update_many({}, {"$set": {"expira_em": passado}})

    response = await client.post("/users/reset-password", json={"token": token, "nova_senha": "NovaSenha1"})
    assert response.status_code == 400

async def errar_login(client, vezes):
    for _ in range(vezes):
        await client.post("/users/login", data={"username": "teste@example.com", "password": "SenhaErrada1"})


@pytest.mark.asyncio
async def test_sexta_tentativa_errada_retorna_423(client, headers_a):
    await errar_login(client, 5)

    response = await client.post("/users/login", data={"username": "teste@example.com", "password": "SenhaErrada1"})
    assert response.status_code == 423


@pytest.mark.asyncio
async def test_bloqueio_vale_mesmo_com_senha_certa(client, headers_a):
    await errar_login(client, 5)

    response = await client.post("/users/login", data={"username": "teste@example.com", "password": "SenhaForte1"})
    assert response.status_code == 423


@pytest.mark.asyncio
async def test_login_certo_zera_as_tentativas(client, headers_a):
    await errar_login(client, 4)
    response = await client.post("/users/login", data={"username": "teste@example.com", "password": "SenhaForte1"})
    assert response.status_code == 200

    await errar_login(client, 4)
    response = await client.post("/users/login", data={"username": "teste@example.com", "password": "SenhaErrada1"})
    assert response.status_code == 401

@pytest.mark.asyncio
async def test_login_errado_nao_loga_a_senha(client, headers_a, caplog):
    caplog.set_level(logging.INFO)
    await client.post("/users/login", data={"username": "teste@example.com", "password": "SenhaErrada1"})

    assert "Login falhou" in caplog.text
    assert "SenhaErrada1" not in caplog.text


@pytest.mark.asyncio
async def test_forgot_password_nao_loga_o_token(client, headers_a, drop_resets, emails_enviados, caplog):
    caplog.set_level(logging.INFO)
    token = await pedir_reset(client, emails_enviados)

    assert "Reset de senha solicitado" in caplog.text
    assert token not in caplog.text

@pytest.mark.asyncio
async def test_cadastro_envia_email_de_verificacao(client, headers_a, emails_verificacao):
    assert len(emails_verificacao) == 1
    assert emails_verificacao[0]["para"] == "teste@example.com"


@pytest.mark.asyncio
async def test_usuario_novo_nao_esta_verificado(client, headers_a):
    response = await client.get("/users/me", headers=headers_a)
    assert response.json()["email_verificado"] is False

def pegar_codigo_verificacao(emails_verificacao):
    corpo = emails_verificacao[0]["corpo"]
    return corpo.split(": ")[1].split("\n")[0]


@pytest.mark.asyncio
async def test_verificar_email_valido_retorna_204(client, headers_a, emails_verificacao):
    token = pegar_codigo_verificacao(emails_verificacao)

    response = await client.post("/users/verify-email", json={"token": token})
    assert response.status_code == 204

    me = await client.get("/users/me", headers=headers_a)
    assert me.json()["email_verificado"] is True


@pytest.mark.asyncio
async def test_verificar_email_token_invalido_retorna_400(client, headers_a):
    response = await client.post("/users/verify-email", json={"token": "codigo-inventado"})
    assert response.status_code == 400


@pytest.mark.asyncio
async def test_verificar_email_token_usado_retorna_400(client, headers_a, emails_verificacao):
    token = pegar_codigo_verificacao(emails_verificacao)
    await client.post("/users/verify-email", json={"token": token})

    response = await client.post("/users/verify-email", json={"token": token})
    assert response.status_code == 400


@pytest.mark.asyncio
async def test_verificar_email_token_expirado_retorna_400(client, headers_a, emails_verificacao):
    token = pegar_codigo_verificacao(emails_verificacao)

    passado = datetime.now(timezone.utc) - timedelta(minutes=1)
    await db._db[EmailVerification._collection].update_many({}, {"$set": {"expira_em": passado}})

    response = await client.post("/users/verify-email", json={"token": token})
    assert response.status_code == 400


@pytest.mark.asyncio
async def test_codigo_de_reset_nao_verifica_email(client, headers_a, drop_resets, emails_enviados):
    token_reset = await pedir_reset(client, emails_enviados)

    response = await client.post("/users/verify-email", json={"token": token_reset})
    assert response.status_code == 400

@pytest.mark.asyncio
async def test_login_devolve_refresh_token_salvo_como_hash(client, headers_a):
    response = await client.post("/users/login", data={"username": "teste@example.com", "password": "SenhaForte1"})
    refresh_token = response.json()["refresh_token"]

    salvo = await db._db[RefreshToken._collection].find_one({"token_hash": calcular_hash(refresh_token)})
    assert salvo is not None

async def pegar_refresh_token(client):
    response = await client.post("/users/login", data={"username": "teste@example.com", "password": "SenhaForte1"})
    return response.json()["refresh_token"]

@pytest.mark.asyncio
async def test_refresh_valido_devolve_tokens_novos(client, headers_a):
    refresh_antigo = await pegar_refresh_token(client)

    response = await client.post("/users/refresh", json={"refresh_token": refresh_antigo})
    assert response.status_code == 200

    novos = response.json()
    assert novos["refresh_token"] != refresh_antigo

    me = await client.get("/users/me", headers={"Authorization": f"Bearer {novos['access_token']}"})
    assert me.status_code == 200


@pytest.mark.asyncio
async def test_refresh_token_invalido_retorna_401(client, headers_a):
    response = await client.post("/users/refresh", json={"refresh_token": "token-inventado"})
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_refresh_token_reutilizado_retorna_401(client, headers_a):
    refresh_token = await pegar_refresh_token(client)
    await client.post("/users/refresh", json={"refresh_token": refresh_token})

    response = await client.post("/users/refresh", json={"refresh_token": refresh_token})
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_refresh_token_expirado_retorna_401(client, headers_a):
    refresh_token = await pegar_refresh_token(client)

    passado = datetime.now(timezone.utc) - timedelta(minutes=1)
    await db._db[RefreshToken._collection].update_many({}, {"$set": {"expira_em": passado}})

    response = await client.post("/users/refresh", json={"refresh_token": refresh_token})
    assert response.status_code == 401

@pytest.mark.asyncio
async def test_logout_retorna_204_e_bloqueia_o_refresh(client, headers_a):
    refresh_token = await pegar_refresh_token(client)

    response = await client.post("/users/logout", json={"refresh_token": refresh_token})
    assert response.status_code == 204

    response = await client.post("/users/refresh", json={"refresh_token": refresh_token})
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_logout_repetido_retorna_204(client, headers_a):
    refresh_token = await pegar_refresh_token(client)
    await client.post("/users/logout", json={"refresh_token": refresh_token})

    response = await client.post("/users/logout", json={"refresh_token": refresh_token})
    assert response.status_code == 204


@pytest.mark.asyncio
async def test_logout_com_token_inventado_retorna_204(client, headers_a):
    response = await client.post("/users/logout", json={"refresh_token": "token-inventado"})
    assert response.status_code == 204


@pytest.mark.asyncio
async def test_logout_encerra_so_a_propria_sessao(client, headers_a):
    sessao_celular = await pegar_refresh_token(client)
    sessao_computador = await pegar_refresh_token(client)

    await client.post("/users/logout", json={"refresh_token": sessao_celular})

    response = await client.post("/users/refresh", json={"refresh_token": sessao_computador})
    assert response.status_code == 200
# Testes da API de usuários: cadastro, login, troca e redefinição de senha, bloqueio de conta,
# logs, verificação de e-mail, refresh token e logout.
# São testes "de ponta a ponta": fazem requisições HTTP para o app (pelo client do conftest)
# e conferem o status e a resposta, usando o banco de testes (taskflow_test).
# O pytest só roda as funções que começam com test_; as outras (pedir_reset, errar_login...) são auxiliares.
import pytest
import logging
from datetime import datetime, timedelta, timezone
from app.core.database import db
from app.modules.users.models.password_reset import PasswordReset
from app.modules.users.models.email_verification import EmailVerification
from app.modules.users.models.refresh_token import RefreshToken
from app.modules.users.services.tokens import calcular_hash

# --- Cadastro ---
# Protege as regras de entrada do cadastro: sucesso (201), e-mail repetido (409) e senha fraca (422).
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

# Cadastra o mesmo e-mail duas vezes: a segunda precisa dar 409 (conflito), senão haveria contas duplicadas.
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

# A senha fraca é barrada pela validação de senha (validate_password) e o FastAPI responde 422.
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


# --- Login ---
# Login certo dá 200; senha errada e e-mail sem cadastro dão o MESMO 401.
# Responder igual nos dois casos impede que alguém descubra quais e-mails têm conta.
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

# --- Troca de senha (usuário logado) ---
# Precisa da senha atual certa (senão 400), e a nova também passa pela regra de senha forte (422).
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

# --- Esqueci a senha / redefinir senha ---
# Auxiliar: pede a redefinição de senha e devolve o código que chegou no e-mail falso.
# O corpo do e-mail é "Seu código para redefinir a senha: CODIGO\nEle expira em 30 minutos.".
# O split(": ")[1] pega o que vem depois dos dois-pontos e o split("\n")[0] corta no fim da linha,
# sobrando só o código. Só funciona com a fixture emails_enviados, que guarda o e-mail em vez de enviá-lo.
async def pedir_reset(client, emails_enviados):
    await client.post("/users/forgot-password", json={"email": "teste@example.com"})
    corpo = emails_enviados[0]["corpo"]
    return corpo.split(": ")[1].split("\n")[0]


# O pedido é aceito (202) e exatamente um e-mail sai, para o endereço certo.
@pytest.mark.asyncio
async def test_forgot_password_envia_email(client, headers_a, drop_resets, emails_enviados):
    response = await client.post("/users/forgot-password", json={"email": "teste@example.com"})
    assert response.status_code == 202
    assert len(emails_enviados) == 1
    assert emails_enviados[0]["para"] == "teste@example.com"


# E-mail sem conta também recebe 202, mas nenhum e-mail é enviado.
# A resposta igual evita revelar quais e-mails estão cadastrados.
@pytest.mark.asyncio
async def test_forgot_password_email_inexistente_retorna_202_sem_email(client, drop_users, drop_resets, emails_enviados):
    response = await client.post("/users/forgot-password", json={"email": "ninguem@example.com"})
    assert response.status_code == 202
    assert emails_enviados == []


# Caminho feliz: o código do e-mail troca a senha, e o login com a senha nova funciona.
@pytest.mark.asyncio
async def test_reset_password_valido_troca_a_senha(client, headers_a, drop_resets, emails_enviados):
    token = await pedir_reset(client, emails_enviados)

    response = await client.post("/users/reset-password", json={"token": token, "nova_senha": "NovaSenha1"})
    assert response.status_code == 204

    response = await client.post("/users/login", data={"username": "teste@example.com", "password": "NovaSenha1"})
    assert response.status_code == 200


# Os três testes seguintes protegem o código: inventado, já usado ou vencido, sempre 400.
@pytest.mark.asyncio
async def test_reset_password_token_invalido_retorna_400(client, headers_a, drop_resets):
    response = await client.post("/users/reset-password", json={"token": "token-falso", "nova_senha": "NovaSenha1"})
    assert response.status_code == 400


# O código só vale uma vez: usar de novo dá 400 (senão quem achasse um e-mail antigo poderia trocar a senha).
@pytest.mark.asyncio
async def test_reset_password_token_usado_retorna_400(client, headers_a, drop_resets, emails_enviados):
    token = await pedir_reset(client, emails_enviados)
    await client.post("/users/reset-password", json={"token": token, "nova_senha": "NovaSenha1"})

    response = await client.post("/users/reset-password", json={"token": token, "nova_senha": "OutraSenha1"})
    assert response.status_code == 400


# "Faz o tempo passar" sem esperar: em vez de aguardar os 30 minutos do código, o teste muda o
# expira_em direto no banco de testes para 1 minuto atrás. Assim o código vence na hora.
# update_many({}, ...) com filtro vazio altera todos os documentos da coleção (aqui só existe um).
@pytest.mark.asyncio
async def test_reset_password_token_expirado_retorna_400(client, headers_a, drop_resets, emails_enviados):
    token = await pedir_reset(client, emails_enviados)

    passado = datetime.now(timezone.utc) - timedelta(minutes=1)
    await db._db[PasswordReset._collection].update_many({}, {"$set": {"expira_em": passado}})

    response = await client.post("/users/reset-password", json={"token": token, "nova_senha": "NovaSenha1"})
    assert response.status_code == 400

# --- Bloqueio de conta ---
# Auxiliar: erra a senha do usuário A várias vezes seguidas.
# No 5º erro (MAX_TENTATIVAS em services/bloqueio.py) o login ainda responde 401, mas a conta fica
# bloqueada; a partir daí o login responde 423 (Locked).
async def errar_login(client, vezes):
    for _ in range(vezes):
        await client.post("/users/login", data={"username": "teste@example.com", "password": "SenhaErrada1"})


# 5 erros bloqueiam a conta, então a 6ª tentativa já dá 423.
@pytest.mark.asyncio
async def test_sexta_tentativa_errada_retorna_423(client, headers_a):
    await errar_login(client, 5)

    response = await client.post("/users/login", data={"username": "teste@example.com", "password": "SenhaErrada1"})
    assert response.status_code == 423


# O bloqueio vale até com a senha certa: senão o atacante só precisaria continuar tentando até acertar.
@pytest.mark.asyncio
async def test_bloqueio_vale_mesmo_com_senha_certa(client, headers_a):
    await errar_login(client, 5)

    response = await client.post("/users/login", data={"username": "teste@example.com", "password": "SenhaForte1"})
    assert response.status_code == 423


# Um login certo zera o contador de erros: 4 erros + acerto + 4 erros + 1 erro = o último é só o 5º
# erro seguido, então ainda dá 401 (e não 423). Sem o zerar, ele seria o 9º erro e a conta já estaria bloqueada.
@pytest.mark.asyncio
async def test_login_certo_zera_as_tentativas(client, headers_a):
    await errar_login(client, 4)
    response = await client.post("/users/login", data={"username": "teste@example.com", "password": "SenhaForte1"})
    assert response.status_code == 200

    await errar_login(client, 4)
    response = await client.post("/users/login", data={"username": "teste@example.com", "password": "SenhaErrada1"})
    assert response.status_code == 401

# --- Logs sem dados sensíveis ---
# caplog é uma fixture do próprio pytest que captura tudo que foi logado durante o teste (caplog.text).
# set_level(logging.INFO) garante que as mensagens de nível INFO também sejam capturadas.
# Os testes conferem que o log existe (a mensagem esperada aparece), mas que a senha/código NÃO aparece:
# logs são lidos por mais gente e guardados por muito tempo, então nunca podem ter segredos.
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

# --- Verificação de e-mail ---
# Aqui não precisa chamar o cadastro: o headers_a já cadastrou o usuário A, e a fixture
# emails_verificacao (autouse) guardou o e-mail que seria enviado.
@pytest.mark.asyncio
async def test_cadastro_envia_email_de_verificacao(client, headers_a, emails_verificacao):
    assert len(emails_verificacao) == 1
    assert emails_verificacao[0]["para"] == "teste@example.com"


# Conta recém-criada começa com email_verificado = False.
@pytest.mark.asyncio
async def test_usuario_novo_nao_esta_verificado(client, headers_a):
    response = await client.get("/users/me", headers=headers_a)
    assert response.json()["email_verificado"] is False

# Auxiliar: tira o código do corpo do e-mail de verificação (mesma ideia do pedir_reset).
# É uma função comum (sem async) porque não faz requisição: só lê a lista de e-mails.
def pegar_codigo_verificacao(emails_verificacao):
    corpo = emails_verificacao[0]["corpo"]
    return corpo.split(": ")[1].split("\n")[0]


# Código certo: 204, e o /users/me passa a mostrar email_verificado = True.
@pytest.mark.asyncio
async def test_verificar_email_valido_retorna_204(client, headers_a, emails_verificacao):
    token = pegar_codigo_verificacao(emails_verificacao)

    response = await client.post("/users/verify-email", json={"token": token})
    assert response.status_code == 204

    me = await client.get("/users/me", headers=headers_a)
    assert me.json()["email_verificado"] is True


# Mesmo trio do reset de senha: código inventado, já usado ou vencido dá 400.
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


# Mesmo truque do reset: muda o expira_em no banco para o passado em vez de esperar.
@pytest.mark.asyncio
async def test_verificar_email_token_expirado_retorna_400(client, headers_a, emails_verificacao):
    token = pegar_codigo_verificacao(emails_verificacao)

    passado = datetime.now(timezone.utc) - timedelta(minutes=1)
    await db._db[EmailVerification._collection].update_many({}, {"$set": {"expira_em": passado}})

    response = await client.post("/users/verify-email", json={"token": token})
    assert response.status_code == 400


# Um código de reset de senha não pode servir para verificar e-mail: cada tipo de código fica na
# sua própria coleção (PasswordReset x EmailVerification), então um não é aceito no lugar do outro.
@pytest.mark.asyncio
async def test_codigo_de_reset_nao_verifica_email(client, headers_a, drop_resets, emails_enviados):
    token_reset = await pedir_reset(client, emails_enviados)

    response = await client.post("/users/verify-email", json={"token": token_reset})
    assert response.status_code == 400

# --- Refresh token e logout ---
# O banco guarda só o hash do refresh token, nunca o token em si (como acontece com as senhas).
# O teste calcula o hash do token recebido e procura por ele: se achou, foi salvo como hash.
@pytest.mark.asyncio
async def test_login_devolve_refresh_token_salvo_como_hash(client, headers_a):
    response = await client.post("/users/login", data={"username": "teste@example.com", "password": "SenhaForte1"})
    refresh_token = response.json()["refresh_token"]

    salvo = await db._db[RefreshToken._collection].find_one({"token_hash": calcular_hash(refresh_token)})
    assert salvo is not None

# Auxiliar: faz um login novo e devolve só o refresh token. Cada login cria uma sessão nova.
async def pegar_refresh_token(client):
    response = await client.post("/users/login", data={"username": "teste@example.com", "password": "SenhaForte1"})
    return response.json()["refresh_token"]

# Refresh certo devolve um par novo (rotação): o refresh token muda e o access token novo funciona no /users/me.
@pytest.mark.asyncio
async def test_refresh_valido_devolve_tokens_novos(client, headers_a):
    refresh_antigo = await pegar_refresh_token(client)

    response = await client.post("/users/refresh", json={"refresh_token": refresh_antigo})
    assert response.status_code == 200

    novos = response.json()
    assert novos["refresh_token"] != refresh_antigo

    me = await client.get("/users/me", headers={"Authorization": f"Bearer {novos['access_token']}"})
    assert me.status_code == 200


# Os três testes seguintes: token inventado, já usado ou vencido dão 401.
@pytest.mark.asyncio
async def test_refresh_token_invalido_retorna_401(client, headers_a):
    response = await client.post("/users/refresh", json={"refresh_token": "token-inventado"})
    assert response.status_code == 401


# Rotação: depois de usado, o refresh token antigo deixa de valer. Se alguém roubar um token já usado, ele não serve.
@pytest.mark.asyncio
async def test_refresh_token_reutilizado_retorna_401(client, headers_a):
    refresh_token = await pegar_refresh_token(client)
    await client.post("/users/refresh", json={"refresh_token": refresh_token})

    response = await client.post("/users/refresh", json={"refresh_token": refresh_token})
    assert response.status_code == 401


# Mesmo truque de "fazer o tempo passar" mexendo no expira_em direto no banco.
@pytest.mark.asyncio
async def test_refresh_token_expirado_retorna_401(client, headers_a):
    refresh_token = await pegar_refresh_token(client)

    passado = datetime.now(timezone.utc) - timedelta(minutes=1)
    await db._db[RefreshToken._collection].update_many({}, {"$set": {"expira_em": passado}})

    response = await client.post("/users/refresh", json={"refresh_token": refresh_token})
    assert response.status_code == 401

# Logout revoga o refresh token: depois dele, o refresh não funciona mais.
@pytest.mark.asyncio
async def test_logout_retorna_204_e_bloqueia_o_refresh(client, headers_a):
    refresh_token = await pegar_refresh_token(client)

    response = await client.post("/users/logout", json={"refresh_token": refresh_token})
    assert response.status_code == 204

    response = await client.post("/users/refresh", json={"refresh_token": refresh_token})
    assert response.status_code == 401


# Logout repetido ou com token inventado também dá 204: sair duas vezes não é erro, e a resposta
# igual não revela se o token existia ou não.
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


# Duas sessões (dois logins, como celular e computador): sair de uma não derruba a outra.
@pytest.mark.asyncio
async def test_logout_encerra_so_a_propria_sessao(client, headers_a):
    sessao_celular = await pegar_refresh_token(client)
    sessao_computador = await pegar_refresh_token(client)

    await client.post("/users/logout", json={"refresh_token": sessao_celular})

    response = await client.post("/users/refresh", json={"refresh_token": sessao_computador})
    assert response.status_code == 200
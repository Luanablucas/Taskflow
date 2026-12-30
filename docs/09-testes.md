# 09 - Testes

Este documento explica como a suíte de testes do TaskFlow é montada: o banco de testes, o cliente HTTP sem servidor, as fixtures do conftest.py e as técnicas usadas (fazer o tempo passar, capturar logs, testar fronteiras, o par 403 x 404). No final há uma tabela com o que cada arquivo cobre e quantos testes tem. Leia antes o documento 00 - Visão geral e o 01 - Configuração e banco; os nomes de rotas e regras citados aqui são explicados nos documentos 03 a 08.

## Visão geral

- Todos os testes ficam em tests/utils/. O arquivo conftest.py dessa pasta guarda as fixtures compartilhadas.
- São 142 testes, todos passando.
- Existem dois tipos:
  - Testes puros: chamam uma função direto, sem banco e sem API (test_rules.py, test_password.py, test_bloqueio.py, test_recorrencia.py, test_string.py). São rápidos e não precisam do Mongo.
  - Testes de API (ponta a ponta): fazem pedidos HTTP para o app e conferem status e resposta, usando o MongoDB no banco taskflow_test (test_users_api.py, test_tasks_api.py, test_rate_limit.py, test_cors.py).
- Ferramentas: pytest (roda os testes), pytest-asyncio (permite testes async), httpx (cliente HTTP).

## pytest.ini

```ini
[pytest]
asyncio_default_fixture_loop_scope = session
asyncio_default_test_loop_scope = session
```

- O que faz: diz ao pytest-asyncio para usar um único event loop para todos os testes e fixtures da sessão.
- Por quê: event loop é o "motor" que roda o código async. O objeto db (AsyncDbEngine) é criado uma vez só, quando o app é importado, e o cliente do Motor fica preso ao loop em que começou a trabalhar. Se cada teste tivesse o seu loop, o segundo teste tentaria usar uma conexão de um loop que já fechou e daria erro.

## O banco de testes: por que DB_NAME vem antes do import

No topo do conftest.py:

```python
import os
os.environ["DB_NAME"] = "taskflow_test"

import pytest
import pytest_asyncio
from httpx import AsyncClient, ASGITransport
from app.main import app
from app.core.database import db
```

Passo a passo do que acontece:

1. A variável de ambiente DB_NAME passa a valer "taskflow_test".
2. Só depois o app é importado. Ao importar, o config.py roda settings = Settings(), e o pydantic-settings lê DB_NAME. Variável de ambiente tem prioridade sobre o .env, então vale "taskflow_test" e não o "CRUD" do .env.
3. O database.py cria o db já apontando para taskflow_test.

Se a ordem fosse invertida (importar o app primeiro), o Settings já teria sido criado com o banco de verdade, e os testes que apagam coleções (drop) apagariam os seus dados reais. Por isso o import fica depois, mesmo parecendo "fora do lugar".

O MONGO_URI e a SECRET_KEY continuam vindo do .env, então ele precisa existir para os testes rodarem.

## A fixture client: HTTP sem servidor

Fixture é uma "preparação" que o pytest roda antes do teste e entrega pronta. O teste só pede pelo nome no parâmetro, por exemplo async def test_x(client, headers_a).

```python
@pytest_asyncio.fixture
async def client():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client
```

- O ASGITransport liga o AsyncClient do httpx direto no objeto app. O pedido é entregue ao FastAPI dentro do próprio processo Python: sem rede, sem uvicorn, sem porta.
- O base_url "http://test" é um endereço de mentira; o httpx exige um, mas ele nunca é acessado.
- O yield entrega o client ao teste; quando o teste termina, o async with fecha o cliente.
- É @pytest_asyncio.fixture (e não @pytest.fixture) porque a fixture é async.
- Todos os pedidos chegam com o IP 127.0.0.1. Isso importa para o rate limit (veja limpar_rate_limit abaixo).

## As fixtures drop_*: banco limpo em cada teste

Cada teste precisa começar com o banco vazio; senão um teste "enxerga" o que o outro criou (por exemplo, o cadastro daria 409 porque o e-mail sobrou de um teste anterior).

```python
@pytest_asyncio.fixture
async def drop_users():
    await db._db[User._collection].drop()
    await db._db[EmailVerification._collection].drop()
    await db._db[RefreshToken._collection].drop()
    yield
    await db._db[User._collection].drop()
    await db._db[EmailVerification._collection].drop()
    await db._db[RefreshToken._collection].drop()
```

- O que vem antes do yield roda antes do teste; o que vem depois roda depois.
- O drop aparece duas vezes: limpa ao começar (caso um teste anterior tenha quebrado no meio) e ao terminar (para não deixar lixo).
- db._db[...] é o acesso direto ao Motor, porque o pyodmongo não tem um "apagar coleção" (veja o documento 01).
- drop_users apaga users, email_verifications e refresh_tokens. drop_tasks apaga a coleção task. drop_resets apaga password_resets.

## headers_a e headers_b: duas usuárias prontas

```python
@pytest_asyncio.fixture
async def headers_a(client, drop_users):
    email = "teste@example.com"
    password = "SenhaForte1"
    token = await criar_usuario_e_logar(client, email=email, password=password)
    return {"Authorization": f"Bearer {token}"}
```

- A função auxiliar criar_usuario_e_logar cadastra a usuária (POST /users/), faz login (POST /users/login com data=, porque o login é formulário OAuth2) e devolve o access token.
- headers_a usa teste@example.com / SenhaForte1; headers_b usa teste2@example.com / SenhaForte2.
- O teste usa assim: client.get("/tasks/", headers=headers_a).
- Ter duas usuárias é o que permite testar isolamento (B não vê as tarefas de A) e compartilhamento (A compartilha com B).
- Elas dependem de drop_users, então a coleção de usuários já começa limpa.

## Fixtures autouse

autouse=True faz a fixture rodar em todos os testes, mesmo sem ser pedida.

### emails_verificacao: nada de e-mail de verdade

```python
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
```

- O monkeypatch (fixture do pytest) troca uma função por outra só durante o teste e desfaz a troca no final.
- A função falsa tem os mesmos parâmetros da verdadeira e só guarda o e-mail numa lista. O teste que precisa do código de verificação pede a fixture pelo nome e lê a lista.
- É autouse porque todo teste que cadastra alguém (inclusive pelas fixtures headers_a e headers_b) tentaria mandar e-mail de verdade.

O detalhe mais importante: o caminho do setattr é o módulo onde a função é USADA (actions.create_user), e não onde ela foi criada (core.email). O create_user faz from app.core.email import enviar_email, o que cria no módulo create_user um nome próprio apontando para a função. Trocar app.core.email.enviar_email não mudaria esse nome, e o e-mail real continuaria sendo enviado.

A fixture emails_enviados faz o mesmo para actions.forgot_password, mas não é autouse: só os testes de forgot/reset de senha a pedem.

### limpar_rate_limit: contadores zerados

```python
@pytest_asyncio.fixture(autouse=True)
async def limpar_rate_limit():
    await db._db[RateLimit._collection].drop()
    yield
```

Todos os pedidos dos testes vêm de 127.0.0.1 e a suíte roda em poucos segundos. Sem essa limpeza, os contadores do rate limit iriam somando de um teste para o outro (por exemplo, o cadastro permite 5 por hora por IP), e lá pelo meio da suíte as rotas começariam a responder 429.

## Técnicas usadas nos testes

### Fazer o tempo passar editando expira_em

Esperar 30 minutos para testar um código de reset vencido seria inviável. Em vez disso, o teste muda a data direto no banco de testes (tests/utils/test_users_api.py):

```python
passado = datetime.now(timezone.utc) - timedelta(minutes=1)
await db._db[PasswordReset._collection].update_many({}, {"$set": {"expira_em": passado}})
```

- update_many({}, ...) com filtro vazio altera todos os documentos da coleção (no teste só existe um).
- O mesmo truque aparece em test_verificar_email_token_expirado_retorna_400, test_refresh_token_expirado_retorna_401 e test_janela_vencida_libera_de_novo (este último muda o expira_em do contador do rate limit pelo pyodmongo).
- Isso também prova que o código compara a data por conta própria, sem depender do TTL do Mongo (que só passaria em ~60s).

### caplog: provar que os logs não vazam segredos

O caplog é uma fixture do pytest que captura tudo o que foi logado durante o teste.

```python
@pytest.mark.asyncio
async def test_login_errado_nao_loga_a_senha(client, headers_a, caplog):
    caplog.set_level(logging.INFO)
    await client.post("/users/login", data={"username": "teste@example.com", "password": "SenhaErrada1"})

    assert "Login falhou" in caplog.text
    assert "SenhaErrada1" not in caplog.text
```

- O teste confere duas coisas: que o log existe (a mensagem esperada aparece) e que o segredo não aparece.
- Conferir só a ausência não bastaria: se o log nem fosse escrito, o teste passaria por engano.
- test_forgot_password_nao_loga_o_token faz o mesmo com o código de reset.

### Regras puras testadas sem banco

As regras de negócio ficam em funções que só recebem valores e devolvem um resultado (services/rules.py, services/bloqueio.py, services/passwords.py). Por isso podem ser testadas em uma linha, sem Mongo:

```python
def test_nao_iniciado_nao_pode_ir_para_finalizado():
    assert pode_mudar("nao iniciado", "finalizado") is False
```

- Funções que dependem de "agora" recebem o agora como parâmetro (esta_atrasada, minutos_restantes). Os testes usam datas fixas (AGORA = datetime(2026, 6, 15, ...)), então o resultado é o mesmo em qualquer dia.
- Já os testes de API usam datas relativas (ONTEM, AMANHA, DEPOIS, LONGE calculadas a partir de datetime.now), porque a API recusa prazo no passado: uma data fixa deixaria de funcionar quando o dia chegasse.
- Detalhe de datas: o Mongo guarda até milissegundos, então uma data com microssegundos não volta igual do banco. Em test_finalizar_tarefa_recorrente_gera_a_proxima a comparação é feita entre duas datas que vieram da API, e não com a constante DEPOIS do arquivo.

### Testar as fronteiras

Um limite precisa ser testado dos dois lados: logo acima (recusa) e exatamente no limite (aceita).

- test_maximo_cinco_tags: 6 tags → 422, e confere que o erro é no campo tags (detail[0]["loc"] == ["body", "tags"]).
- test_cinco_tags_retorna_201: exatamente 5 tags → 201.
- Por que o título é válido nesses testes: uma versão antiga do teste mandava 7 tags e título "ab". O 422 podia vir de qualquer um dos dois erros, e o teste passaria mesmo se o limite de tags estivesse quebrado. A correção foi deixar só um motivo possível para o erro e usar 6 (o primeiro valor proibido) em vez de 7.
- Outros exemplos: test_sexta_tentativa_errada_retorna_423 (5 erros bloqueiam, o 6º pedido já é 423), test_login_acima_do_limite_retorna_429 (20 passam, o 21º é 429) e test_cadastro_acima_do_limite_retorna_429 (5 passam, o 6º é 429).

### O par 403 x 404

Dois testes fazem o mesmo pedido (B tentando compartilhar a tarefa de A), mudando só o acesso de B:

- test_quem_edita_nao_pode_compartilhar: B tem "edicao", já sabe que a tarefa existe, mas só a dona compartilha → 403.
- test_estranho_nao_pode_compartilhar: B não tem acesso nenhum → 404, para não revelar que a tarefa existe.

Juntos eles protegem a ordem das checagens em buscar_tarefa_com_acesso: primeiro "ela existe para você?" (404), depois "você pode fazer isso?" (403). Se alguém inverter a ordem, um dos dois quebra.

### Ver o teste falhar antes de corrigir

Um teste que nunca falhou pode estar testando nada. O hábito do projeto é escrever (ou ajustar) o teste, rodar e ver ele falhar pelo motivo certo, e só então corrigir o código. Exemplos do histórico:

- test_editar_com_id_invalido_retorna_422: a rota PATCH /tasks/{id} recebia id sem tipo, diferente das outras rotas com /{id}. Sem o tipo, o texto "abc" passava direto para a action em vez de ser recusado na entrada. A correção foi declarar id: Id no router, e o teste garante que agora a resposta é 422.
- test_maximo_cinco_tags, citado acima: o teste antigo passava pelo motivo errado (título curto).

## Tabela: arquivo de teste, o que cobre e quantidade

| Arquivo | O que cobre | Testes |
|---|---|---|
| test_rules.py | Regras puras: transições de status (todas as combinações), pode_finalizar, esta_atrasada, proxima_data (diária, semanal, mensal, fim do mês), nivel_de_acesso e tem_acesso | 25 |
| test_password.py | Regras de senha forte (validate_password): senha válida e cada regra quebrada | 5 |
| test_bloqueio.py | minutos_restantes arredonda para cima | 1 |
| test_recorrencia.py | montar_proxima_ocorrencia: datas avançadas, dados copiados, status recomeça, subtarefas desmarcadas | 3 |
| test_string.py | to_lower_case | 1 |
| test_cors.py | Preflight com origem permitida e com origem desconhecida | 2 |
| test_rate_limit.py | 429 no login e no cadastro, Retry-After, contador separado por rota, janela vencida libera | 4 |
| test_users_api.py | Cadastro, login, troca de senha, forgot/reset, bloqueio de conta, logs sem segredos, verificação de e-mail, refresh token e logout | 36 |
| test_tasks_api.py | Isolamento entre usuários, status, validações, edição, subtarefas, soft delete e restore, filtros, busca, ordenação, paginação, índice, estatísticas, recorrência, compartilhamento e permissões, id inválido | 65 |
| Total | | 142 |

Os números foram contados pelas funções que começam com test_ em cada arquivo (não há testes parametrizados, então cada função é um teste).

## Como rodar

Com o MongoDB no ar (docker compose up -d) e o venv ativado:

```bash
# Suíte inteira, saída resumida
python -m pytest -q

# Um arquivo só
python -m pytest tests/utils/test_rules.py -q

# Só os testes cujo nome contém um trecho
python -m pytest -q -k refresh

# Um teste específico de um arquivo
python -m pytest "tests/utils/test_tasks_api.py::test_cinco_tags_retorna_201" -q
```

- O -k filtra pelo nome: -k refresh roda todos os testes com "refresh" no nome; dá para combinar, por exemplo -k "logout and not repetido".
- Use python -m pytest (e não só pytest) para garantir que é o pytest do venv e que a pasta do projeto entra no caminho de import (senão o "from app..." pode falhar).
- Os testes puros rodam mesmo sem o Mongo; os de API não.

## Aviso: não rode duas suítes ao mesmo tempo

Todas as execuções usam o mesmo banco taskflow_test, e as fixtures apagam coleções inteiras (drop) antes e depois de cada teste. Se duas execuções rodarem ao mesmo tempo (por exemplo, dois terminais ou o editor rodando testes em segundo plano), uma apaga os dados que a outra acabou de criar. O resultado são falhas aleatórias que somem quando você roda de novo. Rode uma suíte por vez.

## Resumo em 5 pontos

- O conftest define DB_NAME=taskflow_test antes de importar o app, para que nenhum teste toque no banco de verdade; o pytest.ini usa um único event loop para a sessão.
- A fixture client usa httpx AsyncClient + ASGITransport: os pedidos vão direto ao app, sem servidor; headers_a e headers_b entregam duas usuárias logadas.
- drop_* limpam coleções antes e depois; as autouse emails_verificacao (monkeypatch onde a função é usada) e limpar_rate_limit evitam e-mails reais e 429 acumulados.
- Técnicas: mudar expira_em para "fazer o tempo passar", caplog para provar que logs não têm segredos, regras puras sem banco, fronteiras testadas dos dois lados e o par 403 x 404.
- São 142 testes em 9 arquivos; rode um arquivo com python -m pytest caminho -q, filtre com -k, e nunca rode duas suítes juntas no mesmo banco.

# 00 - Visão geral do TaskFlow

Este documento é a porta de entrada da documentação: explica o que é o TaskFlow, que tecnologias ele usa e por quê, como rodar o projeto na sua máquina, como as pastas estão organizadas e qual caminho um pedido percorre dentro da API. Não é preciso ler nada antes dele. No final há a lista de todos os documentos (00 a 10) e a linha do tempo do projeto.

## O que é o TaskFlow

O TaskFlow é uma API de gerenciamento de tarefas. API (Application Programming Interface) é um programa que não tem tela: ele recebe pedidos HTTP (por exemplo, de um site, de um app ou do Swagger) e devolve respostas em JSON. Quem for construir a tela (o "frontend") conversa com esta API.

### O que ele faz

- Cadastro de usuários com senha forte, e-mail sempre em minúsculas e telefone de 11 caracteres.
- Verificação de e-mail: no cadastro um código é enviado por e-mail; a rota /users/verify-email marca o e-mail como verificado.
- Login com JWT (access token de 60 minutos) e refresh token (7 dias), com rotação do refresh token e logout.
- Troca de senha estando logada (pede a senha atual) e recuperação de senha por e-mail (forgot-password e reset-password, código de 30 minutos e uso único).
- Bloqueio da conta por 15 minutos depois de 5 senhas erradas seguidas (resposta 423).
- Rate limit por IP nas rotas de autenticação (resposta 429 com o cabeçalho Retry-After).
- Logs de segurança que nunca contêm senhas nem tokens (só o user_id).
- CORS liberado só para as origens configuradas.
- CRUD de tarefas: criar, listar, ver uma, editar parcialmente, excluir (soft delete) e restaurar.
- Regras de status: a tarefa anda por "nao iniciado", "em andamento" e "finalizado" seguindo uma tabela de transições.
- Subtarefas embutidas na tarefa (até 20); a tarefa só pode ser finalizada com todas as subtarefas concluídas.
- Listagem com filtros (status, prioridade, tag, atrasadas), busca por texto, ordenação e paginação.
- Campo calculado "atrasada" em cada tarefa.
- Painel de estatísticas (GET /tasks/stats) feito com aggregation do MongoDB.
- Tarefas recorrentes (diária, semanal, mensal): ao finalizar, a próxima ocorrência é criada sozinha.
- Compartilhamento de tarefas com outras pessoas, com permissão de "leitura" ou "edicao", e a lista "compartilhadas comigo".

## A stack e o porquê de cada escolha

"Stack" é o conjunto de tecnologias usadas no projeto.

| Tecnologia | Para que serve | Por que foi escolhida |
|---|---|---|
| FastAPI | Framework web: recebe os pedidos HTTP e chama as funções certas | Valida os dados sozinho com Pydantic, é assíncrono e gera o Swagger (/docs) automaticamente |
| MongoDB | Banco de dados de documentos (JSON) | As tarefas têm listas embutidas (subtarefas, tags, compartilhamentos), que cabem naturalmente num documento |
| pyodmongo (AsyncDbEngine) | ODM: transforma classes Python em documentos do Mongo e vice-versa | É o que a empresa usa. Roda por cima do Motor (driver assíncrono do Mongo). A alternativa descartada foi usar o PyMongo puro |
| Pydantic / pydantic-settings | Validação de dados e leitura das configurações do .env | Já vem com o FastAPI; o pydantic-settings converte os tipos das variáveis de ambiente |
| passlib + bcrypt | Hash de senha | O bcrypt é lento de propósito e usa "sal", o que torna caro testar senhas contra um banco vazado |
| python-jose | Criar e conferir JWT | Biblioteca simples para assinar tokens com HS256 |
| python-dateutil (relativedelta) | Somar "1 mês" a uma data | O timedelta não sabe o que é um mês; o relativedelta sabe (31/01 + 1 mês = 28/02) |
| smtplib (biblioteca padrão) + Mailpit | Enviar e-mails | Em desenvolvimento o Mailpit captura os e-mails sem entregá-los de verdade |
| pytest + pytest-asyncio + httpx | Testes automatizados | O httpx chama a API dentro do próprio processo, sem precisar subir servidor |
| Docker Compose | Subir o MongoDB e o Mailpit com um comando | Ninguém precisa instalar Mongo nem servidor de e-mail na máquina |

## Como rodar o projeto

### 1. Subir o MongoDB e o Mailpit

```bash
docker compose up -d
```

O docker-compose.yml sobe dois containers:

- mongodb (imagem mongo:8) na porta 27017, com os dados guardados no volume mongo-data (não somem quando o container para).
- mailpit na porta 1025 (SMTP, por onde a API envia) e 8025 (interface web). Abra http://localhost:8025 para ver os e-mails "enviados" (códigos de verificação e de reset de senha).

Observação: o docker-compose não sobe a API. A API roda na sua máquina com o uvicorn (passo 5).

### 2. Criar e ativar o ambiente virtual (venv)

Um ambiente virtual é uma pasta com um Python e bibliotecas só deste projeto, para não misturar com outros projetos.

```bash
python3 -m venv venv
source venv/bin/activate
```

### 3. Instalar as dependências

```bash
pip install -r requirements.txt
```

### 4. Criar o arquivo .env

Copie o modelo e edite:

```bash
cp .env.example .env
```

Cada variável corresponde a um campo da classe Settings em app/core/config.py:

| Variável | Obrigatória? | Valor padrão | Para que serve |
|---|---|---|---|
| SECRET_KEY | Sim | (nenhum) | Chave que assina os JWT. Quem tem essa chave consegue fabricar tokens válidos |
| MONGO_URI | Sim | (nenhum) | Endereço do Mongo, por exemplo mongodb://localhost:27017 |
| DB_NAME | Não | CRUD | Nome do banco dentro do Mongo |
| SMTP_HOST | Não | localhost | Servidor de e-mail (o Mailpit) |
| SMTP_PORT | Não | 1025 | Porta SMTP do Mailpit |
| EMAIL_FROM | Não | nao-responda@taskflow.dev | Remetente dos e-mails |
| CORS_ORIGINS | Não | ["http://localhost:3000"] | Endereços de frontend que podem chamar a API pelo navegador. Por ser lista, no .env vai em formato JSON |

O .env.example só traz SECRET_KEY, MONGO_URI e DB_NAME; as outras usam o valor padrão se não forem definidas.

Para gerar uma SECRET_KEY segura:

```bash
python3 -c "import secrets; print(secrets.token_hex(32))"
```

Regra de ouro: nunca commite o .env. Ele guarda segredos (a SECRET_KEY). O .gitignore já ignora .env e .env.*, deixando passar só o .env.example, que é o modelo sem segredos. O .dockerignore também exclui o .env da imagem Docker.

### 5. Rodar a API

```bash
uvicorn app.main:app --reload
```

- app.main:app significa "no arquivo app/main.py, use o objeto chamado app".
- --reload reinicia o servidor sozinho quando você salva um arquivo (só para desenvolvimento).

Com a API no ar, abra http://localhost:8000/docs: é o Swagger, uma página gerada pelo FastAPI onde dá para testar todas as rotas. O botão Authorize faz login em /users/login e passa a mandar o token nas rotas protegidas.

### 6. Rodar os testes

```bash
python -m pytest -q
```

Os testes precisam do MongoDB no ar (usam o banco taskflow_test), mas não precisam do Mailpit nem do uvicorn. Veja o documento 09 - Testes.

## Estrutura de pastas

```text
crud/
├── app/
│   ├── main.py                  # cria o app, liga os routers, CORS e logs
│   ├── core/
│   │   ├── config.py            # Settings (lê o .env)
│   │   ├── database.py          # o objeto db (AsyncDbEngine) compartilhado
│   │   └── email.py             # enviar_email (smtplib)
│   ├── utils/
│   │   └── string.py            # to_lower_case
│   └── modules/
│       ├── users/
│       │   ├── routers/main_routers.py
│       │   ├── actions/         # uma action por arquivo (login.py, create_user.py, ...)
│       │   ├── models/          # user_db.py, user.py, refresh_token.py, rate_limit.py, ...
│       │   └── services/        # auth.py, passwords.py, tokens.py, bloqueio.py, rate_limit.py
│       └── tasks/
│           ├── routers/main_routers.py
│           ├── actions/         # create_task.py, task_edit.py, task_share.py, ...
│           ├── models/task.py
│           └── services/        # rules.py, find_tasks.py, normalize.py, recorrencia.py
├── tests/utils/                 # conftest.py e todos os test_*.py
├── docker-compose.yml           # mongodb + mailpit
├── Dockerfile                   # imagem da API
├── pytest.ini
├── requirements.txt
├── .env.example
└── docs/                        # esta documentação
```

### O papel de cada pasta

- core: infraestrutura que serve a API inteira (configuração, conexão com o banco, envio de e-mail). Não sabe nada de tarefas nem de usuários.
- utils: funções pequenas e genéricas, reaproveitadas por vários módulos (hoje só o to_lower_case).
- modules: cada assunto da API vira um módulo (users, tasks), e todos seguem o mesmo layout da empresa:
  - routers: só "traduzem" HTTP. Declaram a rota (método, caminho, status de sucesso), recebem os dados, pegam o usuário logado com Depends(get_current_user) e chamam a action. Não têm regra de negócio.
  - actions: uma action por arquivo, uma por caso de uso (criar tarefa, mudar status, fazer login...). É aqui que fica a regra de negócio e é aqui que se lança HTTPException (404, 409, 422...).
  - models: as classes Pydantic/pyodmongo. DbModel é o que vai para o banco; MainBaseModel é formato de entrada e saída (veja o documento 01 - Configuração e banco).
  - services: funções de apoio reaproveitadas pelas actions. As regras "puras" (sem banco, sem FastAPI) ficam aqui, como services/rules.py, e por isso podem ser testadas sem subir o Mongo.


## O caminho de um pedido do começo ao fim

Exemplo: a usuária quer marcar uma tarefa como "em andamento".

```text
PATCH /tasks/665f.../status?status=em%20andamento
Authorization: Bearer eyJhbGciOi...
```

Repare que o status vai na query string (depois do ?), e não no corpo JSON, porque a rota declara status: TaskStatus como parâmetro simples.

### Passo a passo

1. O uvicorn recebe o pedido e entrega ao objeto app (app/main.py).
2. O middleware de CORS olha o pedido. Se vier de um navegador com cabeçalho Origin, ele confere se a origem está em CORS_ORIGINS.
3. O FastAPI procura a rota. Como o router de tarefas foi incluído com prefix="/tasks", o caminho /tasks/{id}/status cai em edit_task_router, em app/modules/tasks/routers/main_routers.py:

```python
@router.patch("/{id}/status", name="Mudar status", status_code=status.HTTP_200_OK)
async def edit_task_router(id: Id, status: TaskStatus, user = Depends(get_current_user)):
    return await task_edit(id=id, status=status, user=user)
```

4. Antes de chamar a função, o FastAPI valida os parâmetros: id: Id confere se é um ObjectId válido e status: TaskStatus confere se é um dos três valores permitidos. Se não for, responde 422 sem nem entrar na função.
5. O FastAPI resolve o Depends(get_current_user) (app/modules/users/services/auth.py): lê o cabeçalho Authorization, confere a assinatura e a validade do JWT, pega o id no campo sub e busca o usuário no banco. Qualquer problema vira 401.
6. O router chama a action task_edit (app/modules/tasks/actions/task_edit.py).
7. A action chama o service buscar_tarefa_com_acesso(id, user, "edicao") (services/find_tasks.py), que busca a tarefa no banco (ignorando as excluídas) e confere o nível de acesso: 404 se a pessoa não enxerga a tarefa, 403 se enxerga mas não pode editar.
8. A action usa as regras puras de services/rules.py: pode_mudar (tabela de transições, senão 409) e pode_finalizar (subtarefas abertas, senão 409).
9. A action ajusta concluida_em, muda o status e, se for uma tarefa recorrente sendo finalizada, monta a próxima ocorrência (services/recorrencia.py) e a salva.
10. A action grava a tarefa com await db.save(tarefa) (o db de app/core/database.py).
11. A action devolve a tarefa. O FastAPI transforma o objeto em JSON, incluindo o campo calculado atrasada, e responde 200.

Sobre "filtrar a resposta": nas rotas de tarefas não há response_model, então a tarefa sai inteira (não há nada secreto nela). Onde há dado sensível, o filtro é feito com response_model: por exemplo, GET /users/me usa response_model=UserResponse e por isso o hash da senha e o contador de tentativas nunca saem na resposta.

## Lista de documentos

- 00 - Visão geral: o que é o projeto, stack, como rodar, estrutura de pastas e o caminho de um pedido (este documento).
- 01 - Configuração e banco: main.py, config.py, database.py, email.py, Docker, DbModel x MainBaseModel e índices.
- 02 - Usuários - models: os models do módulo de usuários (User, formatos de entrada e saída, tokens e rate limit).
- 03 - Usuários - actions e rotas: cadastro, login, refresh, logout, troca e recuperação de senha, verificação de e-mail.
- 04 - Segurança: hash de senha, JWT, refresh token, bloqueio de conta, rate limit, logs e CORS.
- 05 - Tarefas - models: Task, CriarTarefa, EditarTarefa, Subtarefa, validações e índices.
- 06 - Tarefas - actions e rotas: CRUD, status, subtarefas, soft delete, listagem e estatísticas.
- 07 - Tarefas recorrentes: como a próxima ocorrência é calculada e criada.
- 08 - Compartilhamento: níveis de acesso, compartilhar, descompartilhar e a lista de compartilhadas.
- 09 - Testes: como a suíte é montada, as fixtures e o que cada arquivo de teste cobre.
- 10 - Limitações conhecidas: o que ainda pode dar errado e como resolveria.

## Linha do tempo do projeto

O projeto foi construído em fases, cada uma com seus testes.

### Fases principais

- Fase 1 - Setup e CRUD base: projeto FastAPI, conexão com o Mongo via pyodmongo, criar, listar, ver, editar e apagar tarefas.
- Fase 2 - Usuários e cadastro: model User, senha forte, hash com bcrypt, e-mail em minúsculas e único.
- Fase 3 - Login JWT e rotas protegidas: login, get_current_user e cada pessoa vendo só as próprias tarefas.
- Fase 4 - Regras de tarefa: tabela de transições de status, subtarefas, soft delete e restore, busca centralizada da tarefa.
- Fase 5 - Listagem: filtros por status, prioridade e tag, atrasadas, busca por texto, ordenação, paginação e índices.
- Fase 6 - Troca e recuperação de senha: change-password, Mailpit, forgot-password e reset-password com código de uso único.
- Fase 7 - Segurança: bloqueio de conta após 5 erros, logs sem dados sensíveis e CORS.
- Fase 8 - Estatísticas: GET /tasks/stats com aggregation ($match, $facet, $group, $count).

### Extras (depois das 8 fases)

- Verificação de e-mail no cadastro.
- Refresh token com rotação e logout.
- Tarefas recorrentes.
- Compartilhamento de tarefas com níveis de acesso.
- Rate limit por IP nas rotas de autenticação.

## Resumo em 5 pontos

- O TaskFlow é uma API de tarefas com usuários, login JWT, subtarefas, recorrência, compartilhamento e estatísticas.
- A stack é FastAPI + MongoDB via pyodmongo (escolhido por ser o padrão da empresa), com bcrypt, JWT, Mailpit e pytest.
- Para rodar: docker compose up -d, venv, pip install -r requirements.txt, .env a partir do .env.example (nunca commitado), uvicorn app.main:app --reload e Swagger em /docs.
- Cada módulo segue o layout routers (HTTP) → actions (regra e HTTPException) → services (apoio e regras puras) → models (formatos e documentos).
- Todo pedido protegido passa por Depends(get_current_user) antes de chegar à action, e é a action que decide o status de erro.

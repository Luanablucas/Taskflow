# 06 - Tarefas: actions e rotas

Este documento percorre todas as rotas do módulo de tarefas (`app/modules/tasks/routers/main_routers.py`), na ordem em que estão declaradas, e explica a action que cada uma chama. Também explica os services usados pelas actions (rules.py, normalize.py, find_tasks.py), a listagem com filtros e paginação, a lixeira (soft delete), as subtarefas, o painel /stats e por que a ordem das rotas importa. Leia antes o documento 05 - Tarefas: os models. Recorrência e compartilhamento têm documentos próprios (07 e 08).

## Como o módulo está organizado

### O que é

Seguindo o layout da empresa, o módulo `app/modules/tasks/` tem quatro pastas:

- `routers/`: as rotas. O router só "traduz" HTTP: lê parâmetros, pega o usuário logado e chama a action.
- `actions/`: uma action por arquivo. Toda regra de negócio e todos os erros (`HTTPException`) ficam aqui.
- `models/`: os formatos de dados (documento 05).
- `services/`: funções de apoio reaproveitadas por várias actions.

Todas as rotas ficam sob o prefixo `/tasks` (definido em `app/main.py` com `include_router(..., prefix="/tasks")`).

### Autenticação em todas as rotas

```python
# app/modules/tasks/routers/main_routers.py
# Depends(get_current_user) em todas as rotas: sem token válido não se chega à action,
# e a action sempre recebe quem está logado (é daí que vem o dono/permissão).
```

`Depends(get_current_user)` é uma "dependência" do FastAPI: antes de rodar a rota, ele roda `get_current_user`, que lê o access token (a pulseira do show) do cabeçalho `Authorization`. Sem pulseira válida, a resposta é **401** e a action nem roda. Por isso o 401 vale para todas as rotas das tabelas abaixo e não será repetido em cada uma.

Teste: `test_listar_tarefas_sem_token_retorna_401`.

### Respostas comuns a todas as rotas com {id}

| Status | Quando |
|---|---|
| 401 | sem token ou token inválido/expirado |
| 422 | `{id}` não tem formato de ObjectId (ex.: `/tasks/abc`), ou corpo/parâmetros inválidos |
| 404 | tarefa não existe, está na lixeira, ou a pessoa não tem nenhum acesso a ela |
| 403 | a pessoa enxerga a tarefa (é convidada), mas o nível dela não basta para a ação |

O 404 e o 403 vêm de `buscar_tarefa_com_acesso` (seção própria mais abaixo, e detalhes no documento 08).

## Os services

### services/rules.py: regras puras

#### O que é

Um arquivo com regras de negócio "puras". Função pura = recebe valores e devolve uma resposta, sem banco, sem FastAPI, sem HTTPException e sem depender da hora atual.

```python
# app/modules/tasks/services/rules.py
# Regras de negócio "puras": funções que só recebem valores e devolvem uma resposta,
# sem banco, sem FastAPI e sem HTTPException. Assim dá para testar tudo sem subir o Mongo
# (tests/utils/test_rules.py). Quem transforma o "False" em erro HTTP são as actions.
```

#### pode_mudar: a tabela de transições de status

```python
# app/modules/tasks/services/rules.py
transicoes_status = {
 "nao iniciado": ["em andamento"],
 "em andamento": ["nao iniciado", "finalizado"],
 "finalizado": ["em andamento"]
}

def pode_mudar(atual: str, novo:str) -> bool:
    return novo in transicoes_status[atual]
```

O dicionário diz, para cada status atual, para onde ele pode ir. Em forma de tabela (linha = de onde, coluna = para onde):

| De \ Para | nao iniciado | em andamento | finalizado |
|---|---|---|---|
| nao iniciado | não (mesmo status) | sim | não (pula etapa) |
| em andamento | sim | não (mesmo status) | sim |
| finalizado | não (volta ao início) | sim (reabrir) | não (mesmo status) |

Pontos importantes:

- Não dá para pular de "nao iniciado" direto para "finalizado": precisa passar por "em andamento".
- Uma tarefa finalizada só pode ser **reaberta** para "em andamento".
- Mudar para o **mesmo** status também dá False (ele não está na própria lista), e a action devolve 409.
- Por que uma tabela em vez de vários `if`? É mais fácil de ler (a regra inteira cabe em 5 linhas) e de mudar (permitir uma transição nova = acrescentar um item na lista).

#### pode_finalizar

```python
# app/modules/tasks/services/rules.py
def pode_finalizar(subtarefas) -> bool:
    return all(sub.concluida for sub in subtarefas)
```

`all(...)` devolve True só se **todos** os itens forem verdadeiros. Com lista vazia, `all()` dá True: uma tarefa sem subtarefas pode ser finalizada normalmente.

#### esta_atrasada

```python
# app/modules/tasks/services/rules.py
def esta_atrasada(data_termino, status, agora) -> bool:
    return data_termino < agora and status != "finalizado"
```

Recebe o "agora" como parâmetro, em vez de chamar `datetime.now()` lá dentro. Assim o teste escolhe a data que quiser (as constantes AGORA, ONTEM, AMANHA de test_rules.py) e o resultado é sempre o mesmo, em qualquer dia. Uma tarefa finalizada nunca conta como atrasada.

O arquivo também tem `proxima_data` (documento 07) e `nivel_de_acesso`/`tem_acesso` (documento 08).

#### Por que funções puras

- Testam-se em uma linha, sem subir Mongo nem API: `assert pode_mudar("nao iniciado", "finalizado") is False`.
- A mesma regra é usada em mais de um lugar (ex.: `esta_atrasada` no campo calculado da Task).
- A action decide o **código HTTP** (409, 403...); a regra só responde verdadeiro ou falso.

#### Por que as funções recebem campos soltos (o import circular)

```python
# app/modules/tasks/services/rules.py
# IMPORTANTE: este arquivo não pode importar task.py, porque task.py já importa daqui
# (esta_atrasada). Um importaria o outro = import circular. Por isso as funções recebem
# os campos soltos (status, subtarefas, owner_id...) em vez da Task inteira.
```

"Import circular" acontece quando o arquivo A importa B e B importa A. O Python começa a carregar A, para no meio para carregar B, e B tenta usar algo de A que ainda não terminou de ser carregado: erro. Como `task.py` precisa de `esta_atrasada` (para o campo `atrasada`), o `rules.py` não pode importar `Task`. A solução foi fazer as regras receberem valores simples (`status`, `subtarefas`, `owner_id`) em vez da Task.

#### Testes que cobrem (tests/utils/test_rules.py)

- Transições: `test_nao_iniciado_pode_ir_para_em_andamento`, `test_nao_iniciado_nao_pode_ir_para_finalizado`, `test_em_andamento_pode_ir_para_nao_iniciado`, `test_em_andamento_pode_ir_para_finalizado`, `test_finalizado_pode_ir_para_em_andamento`, `test_finalizado_nao_pode_ir_para_nao_iniciado`, `test_nao_iniciado_nao_pode_para_nao_iniciado`, `test_em_andamento_nao_pode_para_em_andamento`, `test_finalizado_nao_pode_para_finalizado`.
- Finalizar: `test_pode_finalizar_sem_subtarefas`, `test_pode_finalizar_com_todas_concluidas`, `test_nao_pode_finalizar_com_subtarefa_aberta`.
- Atrasada: `test_atrasada_quando_termino_passou`, `test_nao_atrasada_quando_termino_no_futuro`, `test_finalizada_nunca_esta_atrasada`.

### services/normalize.py

#### O que é

Duas funções de "limpeza" usadas pelos validadores dos models CriarTarefa e EditarTarefa. Ficam num arquivo separado justamente porque são usadas pelos dois models, evitando repetir lógica.

```python
# app/modules/tasks/services/normalize.py
def tags_em_minusculas(tags):
    if tags is None:
        return None
    return [to_lower_case(tag) for tag in tags]

def garantir_utc(data):
        if data is None:
             return None
        if data.tzinfo is None:
            return data.replace(tzinfo=timezone.utc)
        return data
```

#### Como funciona

- `tags_em_minusculas`: devolve uma lista nova com cada tag em minúsculas. Aceita None porque, no EditarTarefa, None significa "não mexer nas tags".
- `garantir_utc`: se a data não tem fuso (`tzinfo is None`), coloca UTC; se já tem, devolve como veio; se é None, devolve None.

#### Por que

Sem o `garantir_utc`, comparar uma data vinda do Mongo (sem fuso) com `datetime.now(timezone.utc)` (com fuso) daria o erro "can't compare offset-naive and offset-aware datetimes".

#### Testes que cobrem

`test_tag_maiuscula_retorna_201`, `test_filtrar_por_tag`; o `garantir_utc` é exercitado por todo teste que compara datas (ex.: `test_data_termino_no_passado_retorna_422`).

### services/find_tasks.py: buscar_tarefa_com_acesso

#### O que é

A porta de entrada única para "buscar UMA tarefa pelo id e checar se o usuário pode mexer nela". Todas as actions que trabalham com `/{id}` (exceto o restore) passam por aqui, cada uma dizendo o nível mínimo: "leitura", "edicao" ou "dono".

#### Como funciona (resumo)

1. Busca a tarefa só pelo id e `deletado_em == None` (sem filtrar dono, porque convidados também podem acessar). Não achou: **404**.
2. Calcula o nível de acesso da pessoa (`nivel_de_acesso`). Nenhum: **404** (não revela que a tarefa existe).
3. Tem acesso, mas abaixo do mínimo (`tem_acesso` falso): **403**.
4. Devolve a tarefa.

#### Por que

Centralizar evita esquecer a checagem de permissão em alguma rota: a action pede a tarefa e já a recebe validada. A explicação completa (inclusive por que a ordem das checagens importa) está no documento 08 - Compartilhamento.

## As rotas, na ordem do router

Ordem de declaração em `main_routers.py`:

| # | Método | Caminho | Action | Nível mínimo |
|---|---|---|---|---|
| 1 | POST | /tasks/ | create_task | usuário logado |
| 2 | GET | /tasks/ | get_tasks | usuário logado (só as próprias) |
| 3 | GET | /tasks/stats | get_stats | usuário logado (só as próprias) |
| 4 | GET | /tasks/compartilhadas | get_shared_tasks | usuário logado (documento 08) |
| 5 | GET | /tasks/{id} | get_task | leitura |
| 6 | PATCH | /tasks/{id}/status | task_edit | edicao |
| 7 | DELETE | /tasks/{id} | task_delete | dono |
| 8 | PATCH | /tasks/{id} | task_update | edicao |
| 9 | POST | /tasks/{id}/subtasks | subtask_create | edicao |
| 10 | PATCH | /tasks/{id}/subtasks/{sub_id} | subtask_update | edicao |
| 11 | DELETE | /tasks/{id}/subtasks/{sub_id} | subtask_delete | edicao |
| 12 | POST | /tasks/{id}/restore | task_restore | dono (consulta própria) |
| 13 | POST | /tasks/{id}/compartilhamentos | task_share | dono (documento 08) |
| 14 | DELETE | /tasks/{id}/compartilhamentos/{user_id} | task_unshare | dono (documento 08) |

## 1. POST /tasks/ - Criar tarefa (create_task)

| Método | Caminho | Quem pode | Corpo | Respostas |
|---|---|---|---|---|
| POST | /tasks/ | qualquer usuário logado | CriarTarefa (JSON) | 201 tarefa criada; 401 sem token; 422 corpo inválido (título curto, mais de 5 tags, Literal inválido, início depois do fim) ou término no passado |

### Como funciona

```python
# app/modules/tasks/actions/create_task.py
async def create_task(task: CriarTarefa, user: User):
    tarefa = Task(**task.model_dump(), owner_id=str(user.id))
    if task.data_termino < datetime.now(timezone.utc):
        raise HTTPException(status_code=422, detail="A data de término não pode estar no passado")
    await db.save(tarefa)
    return tarefa
```

1. Antes da action, o FastAPI valida o corpo com CriarTarefa (Literal, tamanhos, tags, UTC, início antes do fim). Qualquer falha: 422.
2. `task.model_dump()` transforma o corpo num dicionário; o `**` "espalha" esse dicionário como argumentos. Junto, vai `owner_id=str(user.id)`. O resultado é uma Task com status "nao iniciado" (valor padrão) e listas vazias.
3. Se o prazo (`data_termino`) já passou: 422. Esta é a checagem que não pode ficar no model (documento 05).
4. `db.save(tarefa)` grava no Mongo; o pyodmongo preenche `id`, `created_at` e `updated_at`.
5. Devolve a tarefa; a rota responde 201 (Created).

### Por que

- O `owner_id` vem do token, nunca do corpo: ninguém cria tarefa em nome de outra pessoa.
- Só o **término** é checado contra o "agora". A data de início no passado é aceita.

### Testes que cobrem

`test_dono_ve_tarefas`, `test_data_termino_no_passado_retorna_422`, `test_titulo_curto_retorna_422`, `test_maximo_cinco_tags` (6 tags = 422), `test_cinco_tags_retorna_201`, `test_tag_maiuscula_retorna_201`, `test_criar_tarefa_com_recorrencia`, `test_recorrencia_invalida_retorna_422`.

## 2. GET /tasks/ - Listar tarefas (get_tasks)

| Método | Caminho | Quem pode | Parâmetros (query string) | Respostas |
|---|---|---|---|---|
| GET | /tasks/ | usuário logado; vê só as próprias tarefas ativas | status, prioridade, tag, atrasadas, busca, ordenar, ordem (padrão "asc"), pagina (padrão 1, mínimo 1), por_pagina (padrão 10, de 1 a 100) | 200 objeto paginado; 401 sem token; 422 parâmetro inválido (status fora do Literal, pagina=0, por_pagina=500...) |

### Os parâmetros

```python
# app/modules/tasks/routers/main_routers.py
async def show_task_router(
    status: TaskStatus | None = None,
    prioridade: TaskPriority | None = None,
    tag: str | None = None,
    atrasadas: bool | None = None,
    busca: str | None = None,
    user = Depends(get_current_user),
    ordenar: TaskOrdenacao | None = None,
    ordem: TaskOrdem = "asc",
    pagina: int = Query(default=1, ge=1),
    por_pagina: int = Query(default=10, ge=1, le=100),
):
```

Parâmetros que não fazem parte do caminho viram **query string** (o que vem depois do `?` na URL). Exemplo: `GET /tasks/?status=em andamento&tag=trabalho&ordenar=data_termino&ordem=desc&pagina=2`.

`Query(ge=1, le=100)` significa "maior ou igual a 1, menor ou igual a 100". O limite de 100 por página impede que alguém peça a coleção inteira de uma vez.

### Como funciona (passo a passo)

```python
# app/modules/tasks/actions/get_tasks.py
condicoes = [Task.owner_id == str(user.id), Task.deletado_em == None]
```

1. Começa uma lista de condições com as duas que valem sempre: só as minhas tarefas e só as que não estão na lixeira.
2. Para cada filtro enviado, acrescenta uma condição:
   - `status`: `Task.status == status`.
   - `prioridade`: `Task.nivel_prioridade == prioridade`.
   - `tag`: converte para minúsculas (as tags são salvas assim) e acrescenta `Task.tags == tag`. Como `tags` é uma lista, no Mongo "lista == valor" significa "a lista **contém** esse valor".
   - `atrasadas`: acrescenta duas condições, `data_termino < agora` e `status != "finalizado"`. É a mesma regra do `esta_atrasada`, escrita como consulta, porque o campo calculado `atrasada` não existe no banco.
   - `busca`: acrescenta `text(busca)`, a busca de texto do Mongo, que usa o índice `texts` (titulo + descricao).
3. Ordenação: se `ordenar` veio, transforma o nome no campo da Task (dicionário `campos_ordenacao`) e a direção em número (no Mongo, 1 = crescente e -1 = decrescente): `sort((campo, direcao))`. Se não veio, o Mongo devolve na ordem dele.
4. Junta tudo com `and_(*condicoes)`. O `*` "desempacota" a lista: vira `and_(a, b, c)` em vez de `and_([a, b, c])`. A tarefa precisa cumprir **todas** as condições.
5. Chama `db.find_many(..., paginate=True, current_page=pagina, docs_per_page=por_pagina)`.

### O formato da resposta (sempre paginado)

Com `paginate=True`, o pyodmongo não devolve uma lista simples, e sim um objeto:

```json
{
  "current_page": 1,
  "page_quantity": 2,
  "docs_quantity": 3,
  "docs": [ { "id": "...", "titulo": "...", "atrasada": false } ]
}
```

- `current_page`: a página pedida.
- `page_quantity`: quantas páginas existem, arredondando para cima (3 tarefas com 2 por página = 2 páginas).
- `docs_quantity`: o total de tarefas que cumprem o filtro (somando todas as páginas). Conferido no código do pyodmongo: o valor é o `count` da consulta, e não o tamanho da página atual.
- `docs`: as tarefas da página atual.

A rota /tasks/compartilhadas devolve exatamente o mesmo formato.

### Por que

- Sempre paginado: para nunca devolver milhares de tarefas de uma vez.
- Filtros opcionais em lista: cada filtro é uma linha independente, fácil de acrescentar ou retirar.
- Índices: o filtro fixo (`owner_id`) mais `status` e `data_termino` usam o índice composto `owner_status_termino`; a busca usa o índice de texto `texts`. Sem o índice de texto, `text()` daria erro no Mongo.

### Testes que cobrem

`test_dono_ve_tarefas`, `test_outro_usuario_nao_ve_tarefas`, `test_filtrar_por_status`, `test_filtrar_por_prioridade`, `test_filtrar_por_tag`, `test_filtrar_atrasadas`, `test_busca_no_titulo`, `test_busca_na_descricao`, `test_ordem_crescente`, `test_ordenar_decrescente`, `test_primeira_pagina`, `test_segunda_pagina`, `test_tarefa_apagada_some_da_lista`, `test_indice_composto_criado`.

Observação: o filtro de atrasadas não pode ser testado criando a tarefa pela API (a API recusa prazo no passado). Os testes criam a tarefa normalmente e depois mudam as datas direto no banco de testes com `update_one`.

## 3. GET /tasks/stats - Estatísticas (get_stats)

| Método | Caminho | Quem pode | Parâmetros | Respostas |
|---|---|---|---|---|
| GET | /tasks/stats | usuário logado; conta só as próprias tarefas ativas | nenhum | 200 painel; 401 sem token |

Exemplo de resposta:

```json
{
  "total": 3,
  "por_status": {"nao iniciado": 2, "em andamento": 1, "finalizado": 0},
  "por_prioridade": {"baixa": 1, "media": 0, "alta": 2},
  "atrasadas": 0
}
```

### O que é uma aggregation

Uma **aggregation** (agregação) é uma consulta do Mongo feita em etapas, como uma linha de montagem: os documentos entram na primeira etapa, o resultado vai para a segunda, e assim por diante. A lista de etapas se chama **pipeline**. Assim o próprio banco faz as contas e devolve só os números, em vez de a API buscar todas as tarefas e contar em Python.

### Como funciona (passo a passo, com o código real)

**Etapa 1: $match (filtrar)**

```python
# app/modules/tasks/actions/get_stats.py
{"$match": {"owner_id": str(user.id), "deletado_em": None}},
```

Só passam as tarefas da pessoa logada que não estão na lixeira. É o mesmo "filtro fixo" da listagem. Repare que aqui a consulta é escrita como dicionário "cru" do Mongo, e não com `Task.owner_id == ...`, porque a aggregation é executada direto no driver.

**Etapa 2: $facet (várias contagens em paralelo)**

`$facet` recebe o resultado do $match e roda vários "sub-pipelines" sobre as **mesmas** tarefas, cada um com um nome:

```python
# app/modules/tasks/actions/get_stats.py
{"$facet": {
    "por_status": [
        {"$group": {"_id": "$status", "quantidade": {"$sum": 1}}},
    ],
    "por_prioridade": [
        {"$group": {"_id": "$nivel_prioridade", "quantidade": {"$sum": 1}}},
    ],
    "atrasadas": [
        {"$match": {"data_termino": {"$lt": agora}, "status": {"$ne": "finalizado"}}},
        {"$count": "quantidade"},
    ]
}},
```

- `por_status`: `$group` junta as tarefas que têm o mesmo valor em `status` (o `$` antes do nome quer dizer "o valor deste campo"). Para cada grupo, soma 1 por tarefa. Resultado: `[{"_id": "nao iniciado", "quantidade": 2}, {"_id": "em andamento", "quantidade": 1}]`.
- `por_prioridade`: o mesmo, agrupando por `nivel_prioridade`.
- `atrasadas`: um novo `$match` com a regra de atrasada (`$lt` = menor que; `$ne` = diferente de) e depois `$count`, que conta quantas chegaram ali. Devolve `[{"quantidade": 1}]`; se nenhuma chegou, devolve `[]` (lista vazia, e não zero).

**Rodando**

```python
# app/modules/tasks/actions/get_stats.py
resultado = await db._db[Task._collection].aggregate(pipeline).to_list(length=None)
resultado = resultado[0]
```

Até aqui o pipeline era só uma "receita". O pyodmongo não tem atalho para aggregate, então o código usa a coleção "crua" do driver (`db._db[...]`). O `$facet` junta tudo num único documento, por isso a lista tem um item só, e o `[0]` o tira da lista.

**Montando a resposta: o helper preencher**

```python
# app/modules/tasks/actions/get_stats.py
def preencher(grupos, chaves):
    contagem = {chave: 0 for chave in chaves}
    for item in grupos:
        contagem[item["_id"]] = item["quantidade"]
    return contagem
```

O `$group` só devolve grupos que **existem**. Se ninguém tem tarefa finalizada, "finalizado" simplesmente não aparece. O `preencher`:

1. cria um dicionário com todas as chaves valendo 0 (uma "dict comprehension");
2. sobrescreve com as quantidades que vieram do banco.

Assim o painel sempre tem todas as chaves, mesmo as que estão em 0.

**atrasadas e total**

```python
# app/modules/tasks/actions/get_stats.py
atrasadas = resultado["atrasadas"][0]["quantidade"] if resultado["atrasadas"] else 0
...
"total": sum(por_status.values()),
```

- Como o `$count` devolve lista vazia quando não há atrasadas, o código usa 0 nesse caso.
- `total`: cada tarefa tem exatamente um status, então somar as contagens por status dá o total, sem uma contagem extra no banco.

### Por que

- Aggregation em vez de buscar tudo e contar em Python: o banco devolve só alguns números, e não todas as tarefas.
- `$facet`: uma única ida ao banco para as três contagens.
- Não conta tarefas compartilhadas comigo nem as da lixeira: o painel é sobre as minhas tarefas ativas.

### Testes que cobrem

`test_stats_conta_por_status`, `test_stats_nao_conta_tarefas_de_outro_usuario`, `test_stats_nao_conta_tarefas_apagadas`, `test_stats_conta_por_prioridade_e_total`, `test_stats_conta_atrasadas`.

## 4. GET /tasks/compartilhadas - Tarefas compartilhadas comigo (get_shared_tasks)

| Método | Caminho | Quem pode | Parâmetros | Respostas |
|---|---|---|---|---|
| GET | /tasks/compartilhadas | usuário logado | pagina, por_pagina (mesmos limites da listagem) | 200 objeto paginado; 401; 422 paginação inválida |

Explicada em detalhe no documento 08 - Compartilhamento.

## A ordem das rotas e o tipo `id: Id`

### Por que /stats e /compartilhadas vêm antes de /{id}

```python
# app/modules/tasks/routers/main_routers.py
# ATENÇÃO À ORDEM: /stats e /compartilhadas precisam vir ANTES de /{id}.
# O FastAPI testa as rotas na ordem em que foram declaradas; se /{id} viesse primeiro,
# "stats" seria tratado como se fosse o id de uma tarefa.
```

O FastAPI compara a URL com as rotas de cima para baixo e usa a primeira que encaixar. `/{id}` encaixa em **qualquer** texto, inclusive "stats". Se GET /{id} estivesse antes, um GET /tasks/stats chamaria `get_task` com `id="stats"`, e o painel nunca seria alcançado.

### Por que `id: Id` importa (422 em vez de 500)

```python
# app/modules/tasks/routers/main_routers.py
# id: Id (tipo do pyodmongo) valida o formato de ObjectId antes de chegar na action.
@router.get("/{id}", name="Mostrar Tarefa", status_code=status.HTTP_200_OK)
async def show_one_task_router(id: Id, user = Depends(get_current_user)):
```

Um ObjectId tem um formato fixo (24 caracteres hexadecimais). Com `id: Id`, o FastAPI valida esse formato e responde **422** para `/tasks/abc`, antes de chegar na action. Sem o tipo, o texto "abc" iria até a consulta do Mongo, a conversão para ObjectId falharia lá dentro, e a API devolveria **500** (erro interno), que é a resposta errada: o problema é do pedido, não do servidor.

Observação: `sub_id` e o `user_id` do descompartilhar são `str`, sem esse tipo. Eles não vão para uma consulta como ObjectId (são comparados como texto dentro das listas), então um valor inválido apenas não encontra nada.

## 5. GET /tasks/{id} - Mostrar tarefa (get_task)

| Método | Caminho | Quem pode | Parâmetros | Respostas |
|---|---|---|---|---|
| GET | /tasks/{id} | dona, convidado com edição, convidado com leitura | id (ObjectId) | 200 tarefa; 401; 404 não existe, está na lixeira ou sem acesso; 422 id inválido |

### Como funciona

```python
# app/modules/tasks/actions/get_task.py
async def get_task(id: str, user: User):
    tarefa = await buscar_tarefa_com_acesso(id, user, "leitura")
    return tarefa
```

Para só ver, basta o nível mais baixo, "leitura". Todo mundo que tem algum acesso passa; quem não tem recebe 404.

### Testes que cobrem

`test_outro_usuario_nao_acessa_tarefa_pelo_id` (404 para quem não tem acesso), `test_tarefa_apagada_retorna_404`, `test_leitura_pode_ver_a_tarefa`, `test_descompartilhada_perde_o_acesso`.

## 6. PATCH /tasks/{id}/status - Mudar status (task_edit)

| Método | Caminho | Quem pode | Parâmetros | Respostas |
|---|---|---|---|---|
| PATCH | /tasks/{id}/status | dona ou convidado com edição | id; `status` na **query string** (ex.: `?status=em andamento`) | 200 tarefa atualizada; 401; 403 convidado só com leitura; 404; 409 transição proibida ou subtarefas abertas; 422 status fora do Literal ou id inválido |

### Por que uma rota separada

```python
# app/modules/tasks/routers/main_routers.py
# Status tem rota própria (separada do PATCH /{id}) porque segue regras extras: tabela de transições,
# subtarefas concluídas, concluida_em e criação da próxima ocorrência das recorrentes.
```

Repare que o novo status vem como parâmetro de query (os testes usam `params={"status": "em andamento"}`), e não no corpo JSON.

### Como funciona (passo a passo)

```python
# app/modules/tasks/actions/task_edit.py
tarefa = await buscar_tarefa_com_acesso(id, user, "edicao")

if not pode_mudar(tarefa.status, status):
    raise HTTPException(status_code=409, detail=f"Não é possível mudar de {tarefa.status} para {status}")
if status == "finalizado" and not pode_finalizar(tarefa.subtarefas):
    raise HTTPException(status_code=409, detail="A tarefa tem subtarefas abertas")
if status == "finalizado":
    tarefa.concluida_em = datetime.now(timezone.utc)
else:
    tarefa.concluida_em = None
tarefa.status = status
```

1. Busca a tarefa exigindo "edicao" (404/403 conforme o caso).
2. Confere a transição na tabela (`pode_mudar`). Proibida: **409 Conflict** ("conflito com o estado atual").
3. Se está finalizando, confere se todas as subtarefas estão concluídas (`pode_finalizar`). Não estão: 409.
4. Atualiza `concluida_em`: a data de agora se finalizou; None se mudou para qualquer outro status (assim uma tarefa reaberta não fica com uma data de conclusão "velha").
5. Atualiza o status.
6. Se é recorrente e está finalizando pela primeira vez, cria a próxima ocorrência (documento 07).
7. Salva e devolve a tarefa.

### Por que 409

409 significa que o pedido é válido em formato, mas conflita com o estado atual do recurso. "Finalizar" é um pedido legítimo; só não é possível **agora**, a partir de "nao iniciado".

### Testes que cobrem

`test_transicao_valida_retorna_200`, `test_transicao_invalida_retorna_409`, `test_finalizar_tarefa_preenche_concluida_em`, `test_finalizar_com_subtarefa_aberta_retorna_409`, `test_concluir_subtarefa_libera_finalização`, `test_edicao_pode_mudar_status`, e os testes de recorrência (documento 07).

## 7. DELETE /tasks/{id} - Excluir tarefa (task_delete)

| Método | Caminho | Quem pode | Parâmetros | Respostas |
|---|---|---|---|---|
| DELETE | /tasks/{id} | só a dona | id | 204 sem corpo; 401; 403 convidado (mesmo com edição); 404; 422 id inválido |

### Como funciona

```python
# app/modules/tasks/actions/task_delete.py
tarefa = await buscar_tarefa_com_acesso(id, user, "dono")
tarefa.deletado_em = datetime.now(timezone.utc)
await db.save(tarefa)
```

1. Exige nível "dono".
2. Não apaga o documento: preenche `deletado_em` com a data de agora (soft delete).
3. Salva. A action não devolve nada, e a rota responde **204 No Content** ("deu certo, não há corpo").

### Por que soft delete

"Soft delete" (exclusão suave) é marcar como excluído em vez de apagar de verdade. Vantagens:

- dá para desfazer (rota /restore), como uma lixeira;
- todas as buscas filtram `deletado_em == None`, então para o resto da API a tarefa "não existe": some da listagem, do GET por id, do /stats e da lista de compartilhadas.

A alternativa, apagar o documento com `delete`, é irreversível.

### Testes que cobrem

`test_tarefa_apagada_some_da_lista`, `test_tarefa_apagada_retorna_404`, `test_edicao_nao_pode_apagar`, `test_stats_nao_conta_tarefas_apagadas`, `test_tarefa_apagada_some_das_compartilhadas`, `test_outro_usuario_nao_acessa_tarefa_pelo_id`.

## 8. PATCH /tasks/{id} - Editar tarefa (task_update)

| Método | Caminho | Quem pode | Corpo | Respostas |
|---|---|---|---|---|
| PATCH | /tasks/{id} | dona ou convidado com edição | EditarTarefa (todos os campos opcionais) | 200 tarefa atualizada; 401; 403 convidado com leitura; 404; 409 tarefa finalizada; 422 id inválido, corpo inválido, início depois do fim, ou novo término no passado |

### Como funciona (passo a passo)

```python
# app/modules/tasks/actions/task_update.py
tarefa = await buscar_tarefa_com_acesso(id, user, "edicao")
if tarefa.status == "finalizado":
    raise HTTPException(status_code=409, detail="Tarefa finalizada não pode ser editada")
mudancas = dados.model_dump(exclude_none=True)
for campo, valor in mudancas.items():
    setattr(tarefa, campo, valor)
if tarefa.data_inicio > tarefa.data_termino:
    raise HTTPException(status_code=422, detail="Data de inicio não pode ser maior que a de término")
if "data_termino" in mudancas and tarefa.data_termino < datetime.now(timezone.utc):
    raise HTTPException(status_code=422, detail="Data de término não pode estar no passado")
await db.save(tarefa)
return tarefa
```

1. Exige "edicao".
2. Tarefa finalizada fica "congelada": 409. Para mudar algo, primeiro reabre pela rota de status.
3. `model_dump(exclude_none=True)`: só entram no dicionário os campos que vieram preenchidos.
4. Aplica cada mudança com `setattr(objeto, "campo", valor)`, que é o mesmo que `objeto.campo = valor`, mas com o nome do campo numa variável.
5. Confere início antes do fim **depois** de aplicar: a pessoa pode ter mandado só uma das datas, e a outra está no banco. Se der erro, nada foi salvo (as mudanças só existiam na memória).
6. Só barra "prazo no passado" se a pessoa **mudou** o prazo. Assim uma tarefa já atrasada ainda pode ter o título editado sem precisar mexer na data.
7. Salva e devolve.

### Testes que cobrem

`test_editar_titulo`, `test_editar_termino_antes_do_inicio_retorna_422`, `test_editar_tarefa_finalizada_retorna_409`, `test_leitura_nao_pode_editar`, `test_edicao_pode_editar`, `test_editar_com_id_invalido_retorna_422`.

## Subtarefas: visão geral

- Ficam **embutidas** na tarefa (documento 05). Não existe "salvar só a subtarefa": toda action de subtarefa altera a lista na memória e salva a tarefa inteira.
- Todas exigem nível "edicao": mexer em subtarefa é editar a tarefa.
- Limite de **20** por tarefa, porque o documento cresce junto com a lista; sem limite, poderia crescer sem parar (o Mongo tem limite de tamanho por documento).
- Finalizar exige todas concluídas (`pode_finalizar`). O motivo: a subtarefa representa um passo da tarefa; se ainda há um passo aberto, a tarefa não está de fato terminada. Isso também evita uma tarefa "finalizada" com pendências escondidas.
- Para achar uma subtarefa pelo id, as actions usam `next((s for s in tarefa.subtarefas if s.id == sub_id), None)`: devolve a primeira que bater, ou None (o segundo argumento) se nenhuma bater.

## 9. POST /tasks/{id}/subtasks - Adicionar subtarefa (subtask_create)

| Método | Caminho | Quem pode | Corpo | Respostas |
|---|---|---|---|---|
| POST | /tasks/{id}/subtasks | dona ou convidado com edição | `{"titulo": "..."}` (1 a 120 caracteres) | 201 tarefa inteira, com a nova subtarefa; 401; 403 convidado com leitura; 404; 409 já tem 20 subtarefas; 422 |

### Como funciona

1. `buscar_tarefa_com_acesso(id, user, "edicao")`.
2. Se `len(tarefa.subtarefas) >= 20`: 409 "Limite de 20 subtarefas".
3. Acrescenta `Subtarefa(titulo=dados.titulo)` (id novo, `concluida=False`).
4. Salva a tarefa inteira e devolve a tarefa.

Testes: `test_adicionar_subtarefa_retorna_201`, `test_leitura_nao_pode_adicionar_subtarefa`.

## 10. PATCH /tasks/{id}/subtasks/{sub_id} - Editar subtarefa (subtask_update)

| Método | Caminho | Quem pode | Corpo | Respostas |
|---|---|---|---|---|
| PATCH | /tasks/{id}/subtasks/{sub_id} | dona ou convidado com edição | EditarSubtarefa (`titulo` e/ou `concluida`) | 200 tarefa inteira; 401; 403; 404 tarefa ou subtarefa não encontrada; 422 |

### Como funciona

1. Busca a tarefa exigindo "edicao".
2. Procura a subtarefa com `next(...)`. Não achou: 404 "Subtarefa não encontrada".
3. `model_dump(exclude_none=True)` e `setattr` em cada campo enviado. Como `sub` é o **mesmo objeto** que está dentro de `tarefa.subtarefas`, mudar `sub` já muda a tarefa.
4. Salva e devolve a tarefa.

Testes: `test_concluir_subtarefa_libera_finalização`, `test_subtarefa_inexistente_retorna_404`.

## 11. DELETE /tasks/{id}/subtasks/{sub_id} - Excluir subtarefa (subtask_delete)

| Método | Caminho | Quem pode | Parâmetros | Respostas |
|---|---|---|---|---|
| DELETE | /tasks/{id}/subtasks/{sub_id} | dona ou convidado com edição | id, sub_id | 204 sem corpo; 401; 403; 404 tarefa ou subtarefa não encontrada; 422 id inválido |

### Como funciona

1. Busca a tarefa exigindo "edicao".
2. Procura a subtarefa; não achou: 404.
3. `tarefa.subtarefas.remove(sub)`: aqui a exclusão é **de verdade** (sai da lista), diferente da tarefa, que usa soft delete. Uma subtarefa é um detalhe pequeno, sem necessidade de lixeira.
4. Salva; sem return, a rota responde 204.

Teste: `test_remover_subtarefa_retorna_204`.

## 12. POST /tasks/{id}/restore - Restaurar tarefa (task_restore)

| Método | Caminho | Quem pode | Parâmetros | Respostas |
|---|---|---|---|---|
| POST | /tasks/{id}/restore | só a dona | id | 200 tarefa restaurada; 401; 404 não existe, não é dela, ou não está na lixeira; 422 id inválido |

### Como funciona

```python
# app/modules/tasks/actions/task_restore.py
tarefa = await db.find_one(
    Model=Task,
    query=and_(Task.id == id, Task.owner_id == str(user.id), Task.deletado_em != None,)
)
if tarefa is None:
    raise HTTPException(status_code=404, detail="Tarefa não encontrada")
tarefa.deletado_em = None
await db.save(tarefa)
return tarefa
```

1. Faz uma consulta **própria**: id + dona + `deletado_em != None` (está na lixeira).
2. Não achou: 404 (a mesma resposta para "não existe", "não é sua" e "não está excluída").
3. Volta `deletado_em` para None, salva e devolve.

### Por que uma consulta própria, e não buscar_tarefa_com_acesso

`buscar_tarefa_com_acesso` só encontra tarefas **fora** da lixeira (`deletado_em == None`). O restore precisa do contrário: encontrar uma tarefa que **está** excluída. Além disso, só a dona restaura (o filtro `owner_id` já está na consulta; convidados recebem 404, e não 403).

Por que POST e não PATCH? Porque é uma "ação" sobre a tarefa (desfazer a exclusão), e não a edição de um campo enviado pelo cliente.

Testes: `test_restore_traz_a_tarefa_de_volta`, `test_restore_de_tarefa_nao_apagada_retorna_404`.

## 13 e 14. Compartilhar e descompartilhar

| Método | Caminho | Action | Quem pode |
|---|---|---|---|
| POST | /tasks/{id}/compartilhamentos | task_share | só a dona |
| DELETE | /tasks/{id}/compartilhamentos/{user_id} | task_unshare | só a dona |

Explicadas em detalhe no documento 08 - Compartilhamento.

## Resumo em 5 pontos

- O router só traduz HTTP; cada action (um arquivo cada) faz a regra e lança os erros. Todas as rotas exigem token (401 sem ele) e as rotas com `{id}` usam `id: Id`, que transforma id malformado em 422 em vez de 500.
- Regras puras ficam em rules.py (tabela de transições, pode_finalizar, esta_atrasada): testáveis sem banco e sem import circular com task.py. As actions transformam o False em 409/403.
- `buscar_tarefa_com_acesso` é a porta única para ler uma tarefa por id: 404 quando não existe ou não há acesso, 403 quando há acesso mas não o nível exigido (leitura para ver; edição para editar, mudar status e mexer em subtarefas; dono para excluir e compartilhar).
- A listagem monta uma lista de condições (sempre dono + fora da lixeira, mais os filtros enviados), ordena com sort e responde sempre paginada: `{current_page, page_quantity, docs_quantity, docs}`. O /stats usa uma aggregation ($match + $facet) e o helper `preencher` para mostrar zeros.
- Excluir tarefa é soft delete (deletado_em) e o restore tem consulta própria; subtarefas são embutidas, limitadas a 20 e precisam estar todas concluídas para finalizar. /stats e /compartilhadas vêm antes de /{id} no router porque o FastAPI usa a primeira rota que encaixar.

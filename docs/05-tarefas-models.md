# 05 - Tarefas: os models

Este documento explica, campo por campo, o arquivo `app/modules/tasks/models/task.py`: os tipos Literal, os models de entrada (CriarTarefa, CriarSubtarefa, CompartilharTarefa), o model do banco (Task), os models de edição (EditarTarefa, EditarSubtarefa) e os índices. Antes de ler, vale ter lido os documentos anteriores sobre a estrutura do projeto e sobre o pyodmongo (DbModel x MainBaseModel). As rotas que usam estes models estão no documento 06 - Tarefas: actions e rotas.

## Visão geral: por que existem vários models para uma "tarefa"

### O que é

"Model" é uma classe que descreve o formato de um dado: quais campos ele tem, de que tipo, e que regras precisam valer. No pyodmongo existem dois tipos de model:

- **DbModel**: o que é salvo no Mongo. Tem `_collection` (o nome da coleção) e ganha automaticamente `id`, `created_at` e `updated_at`.
- **MainBaseModel**: só um "formato" de entrada ou saída. Nunca vira um documento sozinho no banco.

O comentário do topo do arquivo resume a ideia:

```python
# app/modules/tasks/models/task.py
# Regra geral do pyodmongo: DbModel = o que é salvo no Mongo (tem _collection e id);
# MainBaseModel = só "formatos" de entrada/saída, que nunca viram documento sozinhos.
# Por isso há um model de entrada (CriarTarefa), um de banco (Task) e um de edição parcial (EditarTarefa).
```

### Mapa dos models do arquivo

| Model | Tipo | Para que serve |
|---|---|---|
| CriarTarefa | MainBaseModel | Corpo do POST /tasks |
| Subtarefa | MainBaseModel | Subtarefa embutida dentro da tarefa |
| Compartilhamento | MainBaseModel | Um item da lista de compartilhamentos (quem e com qual permissão) |
| CompartilharTarefa | MainBaseModel | Corpo do POST /tasks/{id}/compartilhamentos |
| CriarSubtarefa | MainBaseModel | Corpo do POST /tasks/{id}/subtasks |
| Task | DbModel + CriarTarefa | O documento salvo na coleção `task` |
| EditarTarefa | MainBaseModel | Corpo do PATCH /tasks/{id} (edição parcial) |
| EditarSubtarefa | MainBaseModel | Corpo do PATCH /tasks/{id}/subtasks/{sub_id} |

### Por que foi feito assim

Separar entrada e banco impede que o cliente mande campos que só o servidor pode decidir. Por exemplo: o corpo do POST não tem `owner_id` nem `status`. Se o model de entrada fosse a própria Task, alguém poderia mandar `"owner_id": "id-de-outra-pessoa"` e criar uma tarefa em nome de outra pessoa.

## Os tipos Literal

### O que é

```python
# app/modules/tasks/models/task.py
TaskStatus = Literal["nao iniciado", "em andamento", "finalizado"]
TaskPriority = Literal["baixa", "media", "alta"]
TaskOrdenacao = Literal["data_termino", "data_inicio", "titulo"]
TaskOrdem = Literal["asc", "desc"]
TaskRecorrencia = Literal["diaria", "semanal", "mensal"]
TaskPermissao = Literal["leitura", "edicao"]
```

`Literal` (do módulo `typing` do Python) diz: "este campo só aceita exatamente estes textos". Qualquer outro valor é recusado.

| Tipo | Valores aceitos | Onde é usado |
|---|---|---|
| TaskStatus | "nao iniciado", "em andamento", "finalizado" | campo `status` da Task; query `status` da listagem e da rota /status |
| TaskPriority | "baixa", "media", "alta" | campo `nivel_prioridade`; query `prioridade` da listagem |
| TaskOrdenacao | "data_termino", "data_inicio", "titulo" | query `ordenar` da listagem |
| TaskOrdem | "asc", "desc" | query `ordem` da listagem |
| TaskRecorrencia | "diaria", "semanal", "mensal" | campo `recorrencia` |
| TaskPermissao | "leitura", "edicao" | permissão de um compartilhamento |

### Como funciona

Quando o FastAPI recebe uma requisição, ele usa o pydantic para validar o corpo e os parâmetros. Se chegar `"status": "pausado"` ou `?ordenar=prioridade`, a validação falha e o FastAPI responde **422 Unprocessable Entity** sozinho, com uma mensagem dizendo qual campo está errado. A action nem chega a rodar.

### Por que foi feito assim

A alternativa seria aceitar `str` e escrever `if status not in [...]: raise HTTPException(422)` em cada action. Com Literal:

- a regra fica em um lugar só (o tipo);
- o /docs do FastAPI mostra a lista de valores possíveis;
- nenhuma action esquece de validar.

Repare que os valores não têm acento ("nao iniciado", "media", "diaria", "edicao"). Isso evita problemas de digitação e de codificação nos clientes da API.

Repare também que TaskPermissao **não** tem "dono": a tarefa tem um único dono (o `owner_id`), e esse nível não pode ser dado a ninguém pelo compartilhamento (veja o documento 08 - Compartilhamento).

### Testes que cobrem

- `test_recorrencia_invalida_retorna_422` (tests/utils/test_tasks_api.py): `"recorrencia": "anual"` volta 422.
- Toda a família de testes de status usa os valores do TaskStatus; os de ordenação usam TaskOrdenacao/TaskOrdem (`test_ordem_crescente`, `test_ordenar_decrescente`).

## CriarTarefa (corpo do POST /tasks)

### O que é

O formato do JSON que o cliente manda para criar uma tarefa.

```python
# app/modules/tasks/models/task.py
class CriarTarefa(MainBaseModel):
    titulo: str = Field(max_length=120, min_length=3)
    descricao: str = Field(text_index=True)
    nivel_prioridade: TaskPriority
    data_inicio: datetime
    data_termino: datetime
    tags: list[str] = Field(default=[], max_length=5)
    recorrencia: TaskRecorrencia | None = None
```

### Os campos

| Campo | Tipo | Obrigatório | Regras |
|---|---|---|---|
| titulo | str | sim | de 3 a 120 caracteres |
| descricao | str | sim | sem limite de tamanho |
| nivel_prioridade | TaskPriority | sim | "baixa", "media" ou "alta" |
| data_inicio | datetime | sim | vira UTC se vier sem fuso |
| data_termino | datetime | sim | vira UTC se vier sem fuso; não pode ser antes do início |
| tags | list[str] | não (padrão `[]`) | no máximo 5 itens; viram minúsculas |
| recorrencia | TaskRecorrencia ou None | não (padrão None) | "diaria", "semanal", "mensal" ou nada |

Dois detalhes que confundem na primeira leitura:

- `max_length=5` numa **lista** não limita o tamanho de cada texto: limita a **quantidade de itens**. Por isso é "no máximo 5 tags".
- `descricao` tem `text_index=True`, mas hoje isso **não tem efeito** (explicado na seção de índices, mais abaixo).

### Validador 1: datas sempre em UTC

```python
# app/modules/tasks/models/task.py
@field_validator("data_inicio", "data_termino", mode="after")
@classmethod
def validar_datas(cls, value):
    return garantir_utc(value)
```

Um `field_validator` é uma função que o pydantic roda para um campo específico. `mode="after"` quer dizer "depois que o pydantic já converteu o texto em datetime". A função `garantir_utc` (em `services/normalize.py`) faz o seguinte:

- se a data veio **sem fuso** (chamada de data "naive", "ingênua"), por exemplo `"2026-05-10T09:00"` sem o `Z` no final, ela recebe o fuso UTC;
- se a data já tem fuso, é devolvida como veio.

Por que isso importa: o Python dá erro ao comparar uma data com fuso e uma sem fuso ("can't compare offset-naive and offset-aware datetimes"). O código compara datas com `datetime.now(timezone.utc)` (que tem fuso) em vários lugares. Além disso, o Mongo devolve as datas **sem fuso** quando a tarefa é lida do banco. Como a Task herda este validador, toda data que volta do banco também ganha o UTC.

### Validador 2: tags em minúsculas

```python
# app/modules/tasks/models/task.py
@field_validator("tags", mode="after")
@classmethod
def tags_minusculas(cls, value):
    return tags_em_minusculas(value)
```

`["Trabalho", "URGENTE"]` vira `["trabalho", "urgente"]`. Assim "Trabalho" e "trabalho" são a mesma tag, e o filtro `?tag=` (que também converte para minúsculas) encontra a tarefa. A decisão foi **converter** em vez de **recusar**: o cliente não recebe erro por causa de maiúsculas.

### Validador 3: início antes do fim (model_validator)

```python
# app/modules/tasks/models/task.py
@model_validator(mode="after")
def validacao_data(self):
    if self.data_inicio > self.data_termino:
        raise ValueError("A data de inicio não pode ser maior que a de fim")
    return self
```

Um `model_validator` olha o objeto **inteiro**, e não um campo só. Ele é necessário aqui porque a regra envolve dois campos ao mesmo tempo. Com `mode="after"`, ele roda depois que os campos individuais já foram validados (inclusive depois do `garantir_utc`, então as duas datas já têm fuso e podem ser comparadas).

Quando o validador lança `ValueError`, o pydantic transforma isso em erro de validação, e o FastAPI responde 422. Datas iguais são aceitas (a condição é `>`, e não `>=`).

### Por que a checagem de "data no passado" NÃO está no model

Esta é uma das decisões mais importantes do arquivo. O comentário no código explica:

```python
# app/modules/tasks/models/task.py
# Por que a checagem de "data no passado" NÃO fica aqui? Porque a Task herda esta classe e
# o pyodmongo revalida a Task toda vez que lê do banco. Uma tarefa criada ontem para hoje
# passaria a dar erro só de ser lida amanhã. Por isso essa regra mora nas actions de criar/editar.
# Já "início antes do fim" é verdade para sempre, então pode ficar no model.
```

Passo a passo do problema que seria criado:

1. A Task herda de CriarTarefa, então herda também todos os validadores.
2. Toda vez que o pyodmongo lê um documento do banco, ele monta um objeto Task, e o pydantic roda os validadores de novo.
3. Se o model tivesse "término não pode estar no passado", uma tarefa criada hoje com prazo para amanhã seria válida hoje, mas depois de amanhã **daria erro só de ser lida**. A listagem quebraria por causa de tarefas antigas.

A regra separa dois tipos de verdade:

- "início antes do fim" é verdade **para sempre** (o tempo passar não muda isso): fica no model;
- "prazo no futuro" só faz sentido **no momento de criar ou editar**: fica nas actions `create_task` e `task_update` (veja o documento 06).

## Subtarefa (embutida)

### O que é

```python
# app/modules/tasks/models/task.py
class Subtarefa(MainBaseModel):
    id: str = Field(default_factory=lambda: str (ObjectId()))
    titulo: str = Field(min_length=1, max_length=120)
    concluida: bool = False
```

Uma subtarefa é um passo menor dentro de uma tarefa ("Comprar passagem" dentro de "Planejar viagem").

### Como funciona

- Ela fica **embutida** (em inglês, "embedded") no documento da tarefa: a lista `subtarefas` é salva dentro da própria tarefa, e não numa coleção separada.
- Por isso ela é MainBaseModel, e não DbModel.
- Como não é documento do Mongo, ela não ganha `id` automático. O código gera um: `default_factory` é uma função chamada cada vez que uma Subtarefa nova é criada sem id; ela cria um `ObjectId()` novo e o transforma em texto com `str(...)`.
- `concluida` começa `False`.

### Por que foi feito assim

- Embutir: a subtarefa só existe junto da tarefa-mãe. Lendo a tarefa, as subtarefas já vêm junto, numa única consulta; salvando a tarefa, as subtarefas são salvas junto. Uma coleção separada exigiria duas consultas e cuidado extra para não sobrar subtarefa "órfã" quando a tarefa fosse excluída.
- Id próprio: sem ele, não daria para editar ou excluir **uma** subtarefa específica pela URL (`/tasks/{id}/subtasks/{sub_id}`). A posição na lista (0, 1, 2...) não serviria, porque muda quando um item é removido.
- O custo de embutir é que o documento cresce junto com a lista; por isso a action limita a 20 subtarefas (documento 06).

## Compartilhamento e CompartilharTarefa

```python
# app/modules/tasks/models/task.py
class Compartilhamento(MainBaseModel):
    user_id: str
    permissao: TaskPermissao

class CompartilharTarefa(MainBaseModel):
    email: EmailStr
    permissao: TaskPermissao

    @field_validator("email", mode="after")
    @classmethod
    def email_minusculo(cls, value):
        return to_lower_case(value)
```

- **Compartilhamento** é um item da lista `compartilhamentos` da Task: com quem (`user_id`) e o que essa pessoa pode fazer (`permissao`). Também é embutido.
- **CompartilharTarefa** é o corpo do POST de compartilhar: a dona informa o **e-mail** da pessoa e a permissão. `EmailStr` valida o formato do e-mail (422 se for inválido). O e-mail é passado para minúsculas para bater com o e-mail do cadastro, que também é salvo em minúsculas.

Por que a requisição usa e-mail, mas o banco guarda user_id? Isso é explicado em detalhe no documento 08 - Compartilhamento. Resumindo: a pessoa conhece o e-mail de quem quer convidar, mas o id é o que nunca muda.

## CriarSubtarefa

```python
# app/modules/tasks/models/task.py
class CriarSubtarefa(MainBaseModel):
    titulo: str = Field(min_length=1, max_length=120)
```

O corpo do POST /tasks/{id}/subtasks tem só o título. O cliente **não** manda `id` nem `concluida`: o id é gerado pelo servidor e toda subtarefa nova começa aberta. A action cria `Subtarefa(titulo=dados.titulo)`.

## Task (o documento salvo no banco)

### O que é

```python
# app/modules/tasks/models/task.py
class Task(DbModel, CriarTarefa):
    _collection: ClassVar = "task"
    _indexes: ClassVar = [ ... ]
    owner_id: str
    status: TaskStatus = "nao iniciado"
    concluida_em: datetime | None = None
    subtarefas: list[Subtarefa] = []
    deletado_em: datetime | None = None
    proxima_ocorrencia_id: str | None = None
    compartilhamentos: list[Compartilhamento] = []
```

A Task herda de **duas** classes:

- de `DbModel`: ganha `id`, `created_at`, `updated_at` e passa a ser salva na coleção `task`;
- de `CriarTarefa`: ganha todos os campos de entrada **e todos os validadores** (UTC, tags em minúsculas, início antes do fim), sem repetir código.

`ClassVar` avisa ao pydantic que `_collection` e `_indexes` são configuração da classe, e não campos da tarefa (não vão para o JSON nem para o banco).

### Campos que a Task adiciona

| Campo | Tipo | Padrão | Para que serve |
|---|---|---|---|
| owner_id | str | (obrigatório) | id da dona, guardado como **texto** (`str(user.id)`). Vem sempre do token, nunca do corpo |
| status | TaskStatus | "nao iniciado" | toda tarefa nova começa aqui; só muda pela rota /status |
| concluida_em | datetime ou None | None | quando foi finalizada; volta a None se reabrir |
| subtarefas | list[Subtarefa] | [] | subtarefas embutidas |
| deletado_em | datetime ou None | None | soft delete: None = ativa; data = na lixeira |
| proxima_ocorrencia_id | str ou None | None | só em recorrentes: id da próxima ocorrência já criada (trava contra duplicatas) |
| compartilhamentos | list[Compartilhamento] | [] | quem mais tem acesso e com qual permissão |

Detalhes que valem a explicação:

- **owner_id como texto**: por isso todas as comparações de dono no código usam `str(user.id)`. Comparar um ObjectId com um texto daria sempre "diferente".
- **deletado_em (soft delete)**: "exclusão suave". Em vez de apagar o documento, a API só marca a data em que foi excluído. A tarefa some de todas as buscas (todas filtram `deletado_em == None`), mas pode voltar pela rota /restore. Detalhes no documento 06.
- **proxima_ocorrencia_id**: explicado no documento 07 - Tarefas recorrentes.
- **Valores padrão em listas novas**: quando o campo `compartilhamentos` foi adicionado, as tarefas que já estavam no banco não tinham esse campo. Como o padrão é `[]`, ao serem lidas elas simplesmente ficam com a lista vazia, sem precisar de migração.

### O campo calculado atrasada

```python
# app/modules/tasks/models/task.py
@computed_field
@property
def atrasada(self) -> bool:
    return esta_atrasada(self.data_termino, self.status, datetime.now(timezone.utc))
```

- `@property` transforma o método num "atributo calculado": acessa-se `tarefa.atrasada`, sem parênteses.
- `@computed_field` faz o pydantic incluir esse valor no JSON de resposta.
- A regra fica em `rules.esta_atrasada`: atrasada = prazo já passou **e** não está finalizada.

Por que calculado e não salvo? Porque mudaria sozinho com o tempo: uma tarefa "em dia" hoje pode estar atrasada amanhã sem ninguém mexer nela. Um campo salvo ficaria desatualizado. Conferido no banco de desenvolvimento: o documento salvo não tem o campo `atrasada`; ele só aparece na resposta da API.

Consequência: não dá para filtrar por `atrasada` no Mongo (o campo não existe lá). Por isso o filtro `?atrasadas=true` da listagem e a contagem do /stats reescrevem a mesma regra como consulta (`data_termino < agora` e `status != "finalizado"`).

### Os índices (_indexes)

Um **índice** é um "sumário" que o Mongo mantém para achar documentos sem ler a coleção inteira, como o índice remissivo de um livro.

```python
# app/modules/tasks/models/task.py
_indexes: ClassVar = [
    IndexModel(
        [("owner_id", ASCENDING), ("status", ASCENDING), ("data_termino", ASCENDING)],
        name="owner_status_termino",
    ),
    IndexModel([("titulo", TEXT), ("descricao", TEXT)], name="texts"),
]
```

**Índice composto `owner_status_termino`** (owner_id + status + data_termino):

- "Composto" = um índice sobre vários campos, nesta ordem.
- A ordem segue a consulta mais comum da API: "as minhas tarefas" (owner_id), filtradas por status, e filtradas/ordenadas por prazo (data_termino, como no filtro de atrasadas).
- Um índice composto também serve para consultas que usam só o começo dele (só owner_id, ou owner_id + status). Por isso owner_id vem primeiro: ele está em toda listagem.

**Índice de texto `texts`** (titulo + descricao):

- É ele que permite a busca `?busca=python` com `text()` na listagem.
- O Mongo só aceita **um** índice de texto por coleção. Por isso os dois campos vão no mesmo índice.
- A busca de texto não diferencia maiúsculas: "python" encontra "Estudar Python".

**Por que declarar `_indexes` desliga o índice de texto automático do pyodmongo**

O pyodmongo tem um atalho: marcar um campo com `Field(text_index=True)` faz ele montar sozinho um índice de texto. Os índices "automáticos" ficam guardados em `_init_indexes`. Só que, ao salvar, o pyodmongo faz isto (conferido no código da biblioteca, `pyodmongo/engines/engines.py`):

```python
# venv/.../pyodmongo/engines/engines.py
try:
    obj_indexes = obj._indexes
except AttributeError:
    obj_indexes = obj._init_indexes
```

Ou seja: se a classe declara `_indexes`, a lista automática (`_init_indexes`) é **ignorada por completo**. Como a Task declara `_indexes` para ter o índice composto, o `text_index=True` da `descricao` deixou de valer. Foi por isso que o índice de texto precisou ser escrito à mão, com os dois campos, dentro de `_indexes`. O comentário no CriarTarefa registra isso:

```python
# app/modules/tasks/models/task.py
# Atenção: esse text_index=True hoje não tem efeito. Como a Task declara _indexes à mão,
# o pyodmongo deixa de criar o índice de texto automático; quem vale é o índice "texts" lá embaixo.
descricao: str = Field(text_index=True)
```

Os índices são criados pelo pyodmongo quando ele salva na coleção. No banco de desenvolvimento a coleção `task` tem exatamente três índices: `_id_` (padrão do Mongo), `owner_status_termino` e `texts`.

### Exemplo de documento completo como fica salvo no Mongo

O exemplo abaixo segue o formato real do banco de desenvolvimento (escrito em "Extended JSON": `$oid` é um ObjectId e `$date` é uma data). Os ids são ilustrativos.

```json
{
  "_id": {"$oid": "6b296985df60f3dc35323768"},
  "titulo": "Planejar viagem",
  "descricao": "Roteiro de férias",
  "nivel_prioridade": "media",
  "data_inicio": {"$date": "2027-01-10T09:00:00.000Z"},
  "data_termino": {"$date": "2027-01-10T18:00:00.000Z"},
  "tags": ["ferias", "pessoal"],
  "recorrencia": "semanal",
  "owner_id": "6b296935df60f3dc35323765",
  "status": "em andamento",
  "concluida_em": null,
  "subtarefas": [
    {"id": "6b2a01c4df60f3dc35323770", "titulo": "Comprar passagem", "concluida": true},
    {"id": "6b2a01d0df60f3dc35323771", "titulo": "Reservar hotel", "concluida": false}
  ],
  "deletado_em": null,
  "proxima_ocorrencia_id": null,
  "compartilhamentos": [
    {"user_id": "6b17fc2a7779bdc49ab5f0fd", "permissao": "edicao"}
  ],
  "created_at": {"$date": "2027-01-05T14:00:00.000Z"},
  "updated_at": {"$date": "2027-01-06T10:30:00.000Z"}
}
```

Diferenças entre o documento salvo e a resposta da API:

- no banco o id se chama `_id` e é um ObjectId; na resposta ele vira `"id"` (texto);
- o campo `atrasada` não existe no banco; ele aparece só na resposta, calculado na hora;
- as datas da resposta vêm em texto ISO com fuso (ex.: `"2027-01-10T18:00:00Z"`).

### Testes que cobrem

- `test_indice_composto_criado`: confere que `owner_status_termino` existe na coleção (via `index_information()`).
- `test_busca_no_titulo` e `test_busca_na_descricao`: só funcionam se o índice `texts` existir com os dois campos.
- `test_filtrar_atrasadas` e `test_stats_conta_atrasadas`: a regra de "atrasada" como consulta.
- `test_finalizar_tarefa_preenche_concluida_em`: o campo `concluida_em`.

## EditarTarefa (corpo do PATCH /tasks/{id})

### O que é

```python
# app/modules/tasks/models/task.py
class EditarTarefa(MainBaseModel):
    titulo: str | None = Field(default=None, min_length=3, max_length=120)
    descricao: str | None = None
    nivel_prioridade: TaskPriority | None = None
    data_inicio: datetime | None = None
    data_termino: datetime | None = None
    tags: list[str] | None = Field(default=None, max_length=5)
    recorrencia: TaskRecorrencia | None = None
```

### Como funciona

- **Todos os campos são opcionais** (padrão None): a pessoa manda só o que quer mudar. A action usa `model_dump(exclude_none=True)`, então quem é None fica de fora e não sobrescreve nada.
- As mesmas regras de formato continuam valendo quando o campo vem: título de 3 a 120, no máximo 5 tags, Literal na prioridade e na recorrência.
- Tem os mesmos validadores de UTC e de tags em minúsculas. É por isso que `garantir_utc` e `tags_em_minusculas` aceitam None (`services/normalize.py`): None aqui significa "não mexer".

### Por que foi feito assim

- **Não tem campo `status`, de propósito.** Mudar status tem regras extras (tabela de transições, subtarefas concluídas, `concluida_em`, próxima ocorrência das recorrentes). Essas regras ficam numa rota própria, PATCH /tasks/{id}/status. Se o PATCH genérico aceitasse status, daria para "pular" todas elas.
- **Não herda de CriarTarefa**: lá os campos são obrigatórios; aqui são todos opcionais. Herdar obrigaria a redeclarar todos os campos de qualquer forma.
- **Não tem o model_validator de início antes do fim**: o EditarTarefa sozinho não consegue checar, porque a pessoa pode mandar só uma das datas (a outra está no banco). Essa checagem é feita na action, depois de aplicar as mudanças (documento 06).

### Testes que cobrem

- `test_editar_titulo`
- `test_editar_termino_antes_do_inicio_retorna_422`
- `test_editar_tarefa_finalizada_retorna_409`

## EditarSubtarefa

```python
# app/modules/tasks/models/task.py
class EditarSubtarefa(MainBaseModel):
    titulo: str | None = Field(default=None, min_length=1, max_length=120)
    concluida: bool | None = None
```

Mesma ideia do EditarTarefa: os dois campos são opcionais, e a action aplica só os que vierem. Assim dá para mandar só `{"concluida": true}` para marcar a subtarefa, sem apagar o título.

Testes: `test_concluir_subtarefa_libera_finalização`, `test_subtarefa_inexistente_retorna_404`.

## Resumo em 5 pontos

- Há um model por "formato": entrada (CriarTarefa, CriarSubtarefa, CompartilharTarefa), banco (Task) e edição parcial (EditarTarefa, EditarSubtarefa). A Task herda de DbModel e de CriarTarefa para reaproveitar campos e validadores.
- Os tipos Literal limitam os valores aceitos; qualquer valor fora da lista vira 422 automático do FastAPI, sem if nas actions.
- Os validadores do model cuidam do que é verdade para sempre (UTC, tags minúsculas, máximo 5 tags, início antes do fim). "Prazo no passado" fica nas actions, porque a Task é revalidada a cada leitura do banco e tarefas antigas quebrariam.
- Subtarefas e compartilhamentos são listas embutidas no documento da tarefa; a subtarefa ganha um id próprio (ObjectId em texto) para ser editada pela URL. `atrasada` é calculado na hora e não é salvo.
- Os índices são o composto `owner_status_termino` (consulta "minhas tarefas por status e prazo") e o de texto `texts` (titulo + descricao). Declarar `_indexes` desliga os índices automáticos do pyodmongo, por isso o `text_index=True` da descricao não tem efeito.

# 07 - Tarefas recorrentes

Este documento explica as tarefas recorrentes: tarefas que se repetem (todo dia, toda semana, todo mês) e que, ao serem finalizadas, geram sozinhas a próxima ocorrência. Cobre o campo `recorrencia`, o cálculo da próxima data com relativedelta, a montagem da tarefa nova, o fluxo dentro da rota de status e a trava contra duplicatas. Leia antes o documento 05 - Tarefas: os models e a parte da rota PATCH /tasks/{id}/status no documento 06 - Tarefas: actions e rotas.

## A ideia geral

### O que é

Uma tarefa como "Reunião de equipe toda segunda" não deveria ser criada à mão toda semana. Com `"recorrencia": "semanal"`, quando a pessoa **finaliza** a tarefa desta semana, a API cria automaticamente a da semana seguinte, com as mesmas informações e as datas avançadas em 7 dias.

A recorrência é uma **cadeia**: cada ocorrência é uma tarefa normal e independente (com id próprio, status próprio, subtarefas próprias), que aponta para a próxima pelo campo `proxima_ocorrencia_id`.

### As peças e onde moram

| Peça | Arquivo | Papel |
|---|---|---|
| Campo `recorrencia` e `proxima_ocorrencia_id` | models/task.py | guardam a frequência e o id da próxima |
| `INTERVALOS_RECORRENCIA` e `proxima_data` | services/rules.py | calculam a próxima data (regra pura) |
| `montar_proxima_ocorrencia` | services/recorrencia.py | monta a tarefa nova na memória |
| `task_edit` | actions/task_edit.py | decide quando criar e salva |

## O campo recorrencia

```python
# app/modules/tasks/models/task.py
TaskRecorrencia = Literal["diaria", "semanal", "mensal"]
...
recorrencia: TaskRecorrencia | None = None
```

- Fica no CriarTarefa (então também na Task, que herda) e no EditarTarefa.
- É opcional: `None` (o padrão) significa "tarefa comum, não se repete".
- Por ser Literal, um valor fora da lista (ex.: "anual") é recusado com **422** pelo próprio FastAPI.

Observação: no PATCH /tasks/{id}, a action usa `exclude_none=True`, então mandar `"recorrencia": null` é o mesmo que não mandar nada. Hoje a edição consegue trocar a frequência (ex.: de "semanal" para "mensal"), mas não consegue tirar a recorrência de uma tarefa.

Testes: `test_criar_tarefa_com_recorrencia` (201 e o campo volta "semanal"), `test_recorrencia_invalida_retorna_422`.

## Calculando a próxima data: INTERVALOS_RECORRENCIA e proxima_data

### O que é

```python
# app/modules/tasks/services/rules.py
INTERVALOS_RECORRENCIA = {
    "diaria": relativedelta(days=1),
    "semanal": relativedelta(weeks=1),
    "mensal": relativedelta(months=1),
}

def proxima_data(data, recorrencia):
    return data + INTERVALOS_RECORRENCIA[recorrencia]
```

### Como funciona

1. O dicionário liga cada frequência ao "tamanho do pulo".
2. `proxima_data` busca o pulo da frequência e soma à data. Com "mensal", soma `relativedelta(months=1)`.

O dicionário segue a mesma ideia da tabela de transições de status: a regra fica em dados, fácil de ler e de estender (uma frequência nova, como "quinzenal", seria só uma linha a mais, além do valor no Literal).

### Por que relativedelta e não timedelta

`timedelta` (da biblioteca padrão do Python) mede durações fixas: dias, horas, segundos. Ele **não sabe o que é "1 mês"**, porque os meses têm tamanhos diferentes (28, 29, 30 ou 31 dias). Somar `timedelta(days=30)` a 31/01 daria 02/03, pulando fevereiro inteiro.

`relativedelta` (da biblioteca `python-dateutil`, adicionada ao requirements.txt junto com esta funcionalidade) avança o **mês do calendário**. Se o dia não existir no mês de destino, ele usa o último dia do mês:

| Data | + relativedelta(months=1) |
|---|---|
| 10/03/2027 | 10/04/2027 |
| 31/01/2027 | 28/02/2027 |
| 31/01/2028 (ano bissexto) | 29/02/2028 |

Para "diaria" e "semanal", `relativedelta(days=1)` e `relativedelta(weeks=1)` dão o mesmo resultado que um timedelta. Usar relativedelta nas três deixa o dicionário uniforme.

Um efeito a conhecer na série mensal: como cada ocorrência é calculada a partir da anterior, uma série que começa em 31/01 vai para 28/02 e, depois, para 28/03 (e não 31/03). O dia "encolhido" de fevereiro passa para as seguintes.

### Por que é uma função pura

`proxima_data` só recebe valores e devolve uma data, então é testada sem banco, com datas fixas.

### Testes que cobrem (tests/utils/test_rules.py)

- `test_proxima_data_diaria`: 10/03/2027 vira 11/03/2027.
- `test_proxima_data_semanal`: 10/03/2027 vira 17/03/2027.
- `test_proxima_data_mensal`: 10/03/2027 vira 10/04/2027.
- `test_proxima_data_mensal_no_fim_do_mes`: 31/01/2027 vira 28/02/2027 (o caso difícil).

## Montando a próxima ocorrência: services/recorrencia.py

### O que é

```python
# app/modules/tasks/services/recorrencia.py
def montar_proxima_ocorrencia(tarefa: Task) ->  Task:
    return Task(
        titulo=tarefa.titulo,
        descricao=tarefa.descricao,
        nivel_prioridade=tarefa.nivel_prioridade,
        tags=tarefa.tags,
        recorrencia=tarefa.recorrencia,
        owner_id=tarefa.owner_id,
        data_inicio=proxima_data(tarefa.data_inicio, tarefa.recorrencia),
        data_termino=proxima_data(tarefa.data_termino, tarefa.recorrencia),
        subtarefas=[Subtarefa(titulo=sub.titulo) for sub in tarefa.subtarefas],
    )
```

A função monta a tarefa nova **só na memória**, sem salvar. Quem salva é a action `task_edit`.

### O que é copiado e o que recomeça

| Campo | Na próxima ocorrência | Por quê |
|---|---|---|
| titulo, descricao, nivel_prioridade, tags | copiados | é "a mesma tarefa" da semana seguinte |
| recorrencia | copiada | mantém a cadeia: a próxima também é recorrente e, ao ser finalizada, gera a seguinte |
| owner_id | copiado | a tarefa nova pertence à mesma pessoa |
| data_inicio, data_termino | avançadas com `proxima_data` | as duas andam o mesmo pulo, então a duração se mantém (9h às 18h continua 9h às 18h) |
| subtarefas | recriadas só com o título | `concluida` volta a False e cada uma ganha um id novo (o `default_factory` gera outro ObjectId) |
| status | não passado: volta ao padrão "nao iniciado" | é uma tarefa nova, ainda não começada |
| concluida_em | não passado: None | ainda não foi concluída |
| proxima_ocorrencia_id | não passado: None | a nova ainda não gerou a seguinte |
| id | não passado: None | o id só passa a existir quando a tarefa é salva |
| compartilhamentos | não passado: lista vazia | a nova ocorrência não herda os convidados da anterior |
| deletado_em | não passado: None | nasce ativa |

A linha das subtarefas é uma "list comprehension": "para cada subtarefa da original, crie uma Subtarefa nova, com o mesmo título". Como só o título é passado, o resto usa os valores padrão do model.

Sobre os compartilhamentos: não copiar foi uma decisão consciente, registrada no comentário do arquivo. Se a dona quiser os mesmos convidados na próxima ocorrência, ela compartilha de novo.

### Por que um arquivo separado (o import circular)

```python
# app/modules/tasks/services/recorrencia.py
# Fica num arquivo separado do rules.py porque precisa importar a Task para criar a tarefa nova,
# e o rules.py não pode importar task.py (import circular). Quem salva é a action task_edit.
```

O caminho dos imports seria um círculo:

- `task.py` importa `esta_atrasada` de `rules.py` (para o campo `atrasada`);
- se `montar_proxima_ocorrencia` ficasse em `rules.py`, `rules.py` precisaria importar `Task` de `task.py`.

Um importaria o outro. Com o arquivo separado, o caminho é em linha reta: `recorrencia.py` importa `task.py` e `rules.py`; `task.py` importa `rules.py`; e `rules.py` não importa ninguém do módulo.

### Testes que cobrem (tests/utils/test_recorrencia.py)

Todos usam a mesma tarefa auxiliar, criada só em memória: semanal, finalizada, segunda 01/03/2027 das 9h às 10h, com uma subtarefa concluída.

- `test_proxima_ocorrencia_avanca_as_datas`: as datas vão para 08/03/2027, 9h e 10h (mesmo horário e duração).
- `test_proxima_ocorrencia_copia_os_dados_e_recomeca`: título, recorrência e dono copiados; status "nao iniciado", `concluida_em` None e `id` None.
- `test_proxima_ocorrencia_desmarca_subtarefas`: a subtarefa vem com o mesmo título, mas `concluida` False.

## O fluxo na rota de status (task_edit)

### Como funciona

A próxima ocorrência nasce dentro da action da rota PATCH /tasks/{id}/status:

```python
# app/modules/tasks/actions/task_edit.py
tarefa.status = status
if status == "finalizado" and tarefa.recorrencia is not None and tarefa.proxima_ocorrencia_id is None:
    proxima = montar_proxima_ocorrencia(tarefa)
    await db.save(proxima)
    tarefa.proxima_ocorrencia_id = str(proxima.id)

await db.save(tarefa)
return tarefa
```

Passo a passo, quando alguém pede `?status=finalizado`:

1. `buscar_tarefa_com_acesso(id, user, "edicao")` (dona ou convidado com edição).
2. `pode_mudar` confere a transição (precisa estar "em andamento"); senão, 409.
3. `pode_finalizar` confere as subtarefas; se houver alguma aberta, 409.
4. `concluida_em` recebe a data de agora e `status` vira "finalizado".
5. As três condições para gerar a próxima:
   - está finalizando (`status == "finalizado"`);
   - a tarefa é recorrente (`recorrencia is not None`);
   - ainda não gerou uma próxima (`proxima_ocorrencia_id is None`).
6. Se as três valem: monta a próxima, **salva a próxima primeiro** (é o save que dá um id a ela) e carimba a original com `proxima_ocorrencia_id = str(proxima.id)`. O `str` converte o id do pyodmongo para texto, que é o tipo do campo.
7. Salva a original e devolve. A resposta já traz o `proxima_ocorrencia_id` preenchido.

Repare que a próxima ocorrência é criada com o `owner_id` da tarefa original, mesmo quando quem finalizou foi um convidado com edição: a tarefa nova é sempre da dona.

### Por que a geração fica na finalização

A próxima ocorrência só faz sentido quando a atual termina. Criar todas as ocorrências futuras de uma vez (ex.: 52 semanas) encheria o banco de tarefas que talvez nunca sejam usadas, e mudar algo na série exigiria mexer em todas.

## proxima_ocorrencia_id: a trava contra duplicatas

### O problema

A tabela de transições permite reabrir uma tarefa finalizada ("finalizado" para "em andamento") e finalizar de novo. Sem trava, este caminho criaria cópias repetidas:

1. finaliza: cria a ocorrência da semana seguinte;
2. reabre (para corrigir algo);
3. finaliza de novo: criaria **outra** ocorrência da semana seguinte.

### A solução

```python
# app/modules/tasks/models/task.py
# Só usado em tarefas recorrentes: guarda o id da próxima ocorrência já criada.
# Serve de "trava" para não criar outra cópia se a tarefa for reaberta e finalizada de novo.
proxima_ocorrencia_id: str | None = None
```

Na primeira finalização, o campo é preenchido. Ao reabrir, o código zera `concluida_em`, mas **não** mexe em `proxima_ocorrencia_id`. Na segunda finalização, a terceira condição (`proxima_ocorrencia_id is None`) é falsa, e nada novo é criado.

O campo também serve de "ponteiro": dá para navegar de uma ocorrência para a seguinte com GET /tasks/{proxima_ocorrencia_id}.

### Testes que cobrem

- `test_finalizar_de_novo_nao_duplica_a_proxima`: finaliza, reabre e finaliza de novo; a listagem continua com só 2 tarefas (a original e a próxima).
- `test_finalizar_tarefa_comum_nao_gera_proxima`: sem recorrência, `proxima_ocorrencia_id` fica None e a lista continua com 1 tarefa.

## Exemplo completo com datas reais

Tarefa semanal criada pela Ana:

```json
{
  "titulo": "Reunião de equipe",
  "descricao": "Alinhamento semanal",
  "nivel_prioridade": "media",
  "data_inicio": "2027-01-10T09:00:00Z",
  "data_termino": "2027-01-10T18:00:00Z",
  "tags": ["trabalho"],
  "recorrencia": "semanal"
}
```

A tarefa tem uma subtarefa, "Preparar pauta", e foi compartilhada com a Maria (edição).

| Passo | Pedido | Resultado |
|---|---|---|
| 1 | POST /tasks/ | 201. Tarefa A: 10/01/2027 9h às 18h, "nao iniciado", `proxima_ocorrencia_id` null |
| 2 | PATCH /tasks/{A}/status?status=em andamento | 200 |
| 3 | PATCH /tasks/{A}/subtasks/{sub} com `{"concluida": true}` | 200 |
| 4 | PATCH /tasks/{A}/status?status=finalizado | 200. A vira "finalizado", `concluida_em` preenchida. A API cria a tarefa B e A passa a ter `proxima_ocorrencia_id` = id de B |
| 5 | GET /tasks/{B} | B: 17/01/2027 9h às 18h, "nao iniciado", recorrência "semanal", subtarefa "Preparar pauta" desmarcada (com id novo), `compartilhamentos` vazio |
| 6 | PATCH /tasks/{A}/status?status=em andamento | 200. A reaberta: `concluida_em` volta a null; `proxima_ocorrencia_id` continua apontando para B |
| 7 | PATCH /tasks/{A}/status?status=finalizado | 200. Nenhuma tarefa nova (a trava funcionou). Continuam só A e B |
| 8 | Mais tarde, B é finalizada | A API cria C: 24/01/2027 9h às 18h. A cadeia continua |

Se a mesma tarefa fosse "mensal" e começasse em 31/01/2027, a próxima seria 28/02/2027.

## A lição da precisão de milissegundos do Mongo

### O que aconteceu

O teste da API compara o prazo da próxima ocorrência com o prazo da original mais 7 dias. A primeira ideia seria comparar com a constante `DEPOIS` do próprio arquivo de teste (a data enviada na criação). Isso não funciona:

- o Python guarda datas com precisão de **microssegundos** (6 casas depois do segundo, ex.: `18:00:58.284731`);
- o Mongo guarda datas só até os **milissegundos** (3 casas, ex.: `18:00:58.284`).

A data enviada volta do banco "cortada", e a comparação com a constante original falharia por alguns microssegundos.

### A solução no teste

```python
# tests/utils/test_tasks_api.py (test_finalizar_tarefa_recorrente_gera_a_proxima)
termino_original = datetime.fromisoformat(response.json()["data_termino"])
assert datetime.fromisoformat(proxima["data_termino"]) == termino_original + timedelta(days=7)
```

As duas datas comparadas vieram da API (a da original, na resposta da finalização, e a da próxima, no GET). As duas já passaram pelo banco, então têm a mesma precisão.

Lição geral: ao testar datas que passam pelo Mongo, compare com valores que também passaram pelo Mongo, ou compare com uma tolerância. Aqui `timedelta(days=7)` serve porque, para "semanal", somar `relativedelta(weeks=1)` dá exatamente 7 dias.

## Testes que cobrem (lista completa)

Em tests/utils/test_rules.py (puros):

- `test_proxima_data_diaria`
- `test_proxima_data_semanal`
- `test_proxima_data_mensal`
- `test_proxima_data_mensal_no_fim_do_mes`

Em tests/utils/test_recorrencia.py (puros, Task só em memória):

- `test_proxima_ocorrencia_avanca_as_datas`
- `test_proxima_ocorrencia_copia_os_dados_e_recomeca`
- `test_proxima_ocorrencia_desmarca_subtarefas`

Em tests/utils/test_tasks_api.py (pela API, com banco de testes):

- `test_criar_tarefa_com_recorrencia`
- `test_recorrencia_invalida_retorna_422`
- `test_finalizar_tarefa_recorrente_gera_a_proxima`
- `test_finalizar_tarefa_comum_nao_gera_proxima`
- `test_finalizar_de_novo_nao_duplica_a_proxima`

Os testes de API usam o auxiliar `finalizar_tarefa`, que passa antes por "em andamento" (pular essa etapa daria 409).

## Resumo em 5 pontos

- `recorrencia` é um Literal opcional ("diaria", "semanal", "mensal"); a próxima ocorrência é criada só quando a atual é finalizada, pela rota PATCH /tasks/{id}/status.
- `proxima_data` usa relativedelta, e não timedelta, porque "1 mês" não tem tamanho fixo: 31/01 + 1 mês = 28/02 (29/02 em ano bissexto).
- `montar_proxima_ocorrencia` copia título, descrição, prioridade, tags, recorrência e dono; avança as duas datas; recria as subtarefas desmarcadas e com ids novos; e deixa status, concluida_em, proxima_ocorrencia_id, id e compartilhamentos com os valores padrão.
- Ela mora em services/recorrencia.py, e não em rules.py, para evitar o import circular (task.py importa rules.py, então rules.py não pode importar Task).
- `proxima_ocorrencia_id` é a trava: finalizar, reabrir e finalizar de novo não cria uma segunda cópia. Nos testes, datas que passam pelo Mongo perdem os microssegundos, por isso a comparação usa duas datas vindas da API.

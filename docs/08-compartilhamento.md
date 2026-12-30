# 08 - Compartilhamento de tarefas

Este documento explica a funcionalidade de compartilhamento completa: como a dona de uma tarefa dá acesso a outras pessoas (com permissão de leitura ou de edição), como a API decide o que cada pessoa pode fazer, e como a convidada encontra as tarefas compartilhadas com ela. Leia antes o documento 05 - Tarefas: os models e o documento 06 - Tarefas: actions e rotas, porque aqui usamos as rotas de lá.

## A ideia geral

### O que é

Toda tarefa tem uma única **dona** (o campo `owner_id`). A dona pode convidar outras pessoas, dando a cada uma uma **permissão**:

- **leitura**: só ver a tarefa;
- **edicao**: ver, editar os dados, mudar o status e mexer nas subtarefas.

Excluir, restaurar, compartilhar e descompartilhar continuam sendo só da dona.

### As peças e onde moram

| Peça | Arquivo |
|---|---|
| Models Compartilhamento e CompartilharTarefa; campo `compartilhamentos` da Task | app/modules/tasks/models/task.py |
| NIVEIS_DE_ACESSO, nivel_de_acesso, tem_acesso | app/modules/tasks/services/rules.py |
| buscar_tarefa_com_acesso | app/modules/tasks/services/find_tasks.py |
| task_share, task_unshare, get_shared_tasks | app/modules/tasks/actions/ |
| Rotas | app/modules/tasks/routers/main_routers.py |

## O model

### O que é

```python
# app/modules/tasks/models/task.py
class Compartilhamento(MainBaseModel):
    user_id: str
    permissao: TaskPermissao          # Literal["leitura", "edicao"]

class CompartilharTarefa(MainBaseModel):
    email: EmailStr
    permissao: TaskPermissao

class Task(DbModel, CriarTarefa):
    ...
    compartilhamentos: list[Compartilhamento] = []
```

- **Compartilhamento**: um item da lista guardada dentro da tarefa (embutido, como as subtarefas): com quem e com qual permissão.
- **CompartilharTarefa**: o corpo do POST de compartilhar. A dona informa o e-mail da convidada e a permissão.
- **compartilhamentos**: a lista na Task. Começa vazia. Tarefas antigas (de antes desta funcionalidade) também ficam com a lista vazia ao serem lidas, graças ao valor padrão.

No banco, fica assim:

```json
"compartilhamentos": [
  {"user_id": "6b17fc2a7779bdc49ab5f0fd", "permissao": "edicao"},
  {"user_id": "6b17fc2a7779bdc49ab5f0ff", "permissao": "leitura"}
]
```

### Por que o banco guarda user_id, e não e-mail

- O **id nunca muda**. Um e-mail pode mudar; se a lista guardasse e-mails, uma troca de e-mail faria a pessoa perder o acesso (ou, pior, o acesso passaria para quem ficasse com o e-mail antigo).
- Toda checagem de acesso compara com `str(user.id)`, que já vem pronto do token. Com e-mail, cada checagem precisaria de uma consulta extra ao banco de usuários.
- É o mesmo formato do `owner_id` (id como texto), então as comparações são iguais para dona e convidados.

### Por que a requisição usa e-mail

A dona conhece o e-mail de quem quer convidar, e não o id interno do banco. Por isso o POST recebe `email`, e a action faz a "tradução" e-mail para id uma única vez, na hora de compartilhar. O e-mail é passado para minúsculas no validador do CompartilharTarefa, para bater com o cadastro (que também guarda e-mails em minúsculas).

Já a rota de **descompartilhar** usa o `user_id` na URL, porque é isso que está salvo na lista (e é o que a dona vê na resposta da tarefa).

### Por que não existe a permissão "dono"

`TaskPermissao` só tem "leitura" e "edicao". A tarefa tem um único dono, definido pelo `owner_id`; esse nível não pode ser dado a ninguém pela lista. Mandar `"permissao": "dono"` no corpo dá 422 automático (Literal).

## A escada de acesso: NIVEIS_DE_ACESSO, nivel_de_acesso e tem_acesso

### O que é

Os níveis de acesso funcionam como uma **escada**: leitura (degrau 1) < edição (degrau 2) < dono (degrau 3). Quem está num degrau pode tudo o que os degraus de baixo podem, mas nada dos de cima.

```python
# app/modules/tasks/services/rules.py
NIVEIS_DE_ACESSO = {"leitura": 1, "edicao": 2, "dono": 3}

def nivel_de_acesso(owner_id, compartilhamentos, user_id):
    if owner_id == user_id:
        return "dono"
    for compartilhamento in compartilhamentos:
        if compartilhamento.user_id == user_id:
            return compartilhamento.permissao
    return None

def tem_acesso(acesso, minimo) -> bool:
    return NIVEIS_DE_ACESSO[acesso] >= NIVEIS_DE_ACESSO[minimo]
```

### Como funciona

`nivel_de_acesso(owner_id, compartilhamentos, user_id)` responde "qual é o degrau desta pessoa nesta tarefa?":

1. Se a pessoa é a dona, devolve "dono" na hora, sem nem olhar a lista (o `return` encerra a função ali).
2. Senão, percorre a lista de compartilhamentos procurando o `user_id` da pessoa. Achou: devolve a permissão dela ("leitura" ou "edicao").
3. Se o `for` terminou sem achar, devolve `None`: a pessoa não tem acesso nenhum.

`tem_acesso(acesso, minimo)` responde "esse degrau alcança o mínimo exigido?", transformando os nomes em números e comparando com `>=`:

| tem_acesso(...) | Conta | Resultado |
|---|---|---|
| ("edicao", "leitura") | 2 >= 1 | True |
| ("leitura", "edicao") | 1 >= 2 | False |
| ("edicao", "dono") | 2 >= 3 | False |
| ("dono", "edicao") | 3 >= 2 | True |

### Por que foi feito assim

- Os números transformam "precisa de pelo menos edição" numa simples comparação. A alternativa seria listar, para cada ação, todas as permissões aceitas (`if acesso in ["edicao", "dono"]`), o que é mais fácil de errar.
- Funções puras: testadas sem banco em test_rules.py (com "ana" como dona, "maria" com edição, "joao" com leitura e "pedro" de fora).
- Recebem campos soltos (`owner_id`, `compartilhamentos`), e não a Task, pelo mesmo motivo das outras regras: rules.py não pode importar task.py (import circular, documento 06).
- O loop em Python aqui está certo porque a tarefa **já está na memória** (foi buscada pelo id). Compare com a lista de compartilhadas, mais abaixo, em que quem procura nas listas é o banco.

## buscar_tarefa_com_acesso: a porta de entrada

### O que é

A função que todas as actions de `/{id}` usam (menos o restore) para buscar a tarefa e checar a permissão de uma vez só. Cada action diz o degrau mínimo.

```python
# app/modules/tasks/services/find_tasks.py
async def buscar_tarefa_com_acesso(id: str, user: User, minimo: str) -> Task:
    tarefa = await db.find_one(
        Model=Task,
        query=and_(Task.id == id, Task.deletado_em == None),
    )
    if tarefa is None:
        raise HTTPException(status_code=404, detail="Tarefa não encontrada")

    acesso = nivel_de_acesso(tarefa.owner_id, tarefa.compartilhamentos, str(user.id))
    if acesso is None:
        raise HTTPException(status_code=404, detail="Tarefa não encontrada")

    if not tem_acesso(acesso, minimo):
        raise HTTPException(status_code=403, detail="Você não tem permissão para essa ação")

    return tarefa
```

### Como funciona (passo a passo)

1. **Busca só pelo id** (e fora da lixeira). Não filtra pela dona, porque convidados também precisam encontrar a tarefa. Tarefa inexistente ou na lixeira: **404**.
2. **Calcula o degrau** da pessoa com `nivel_de_acesso`. Nenhum (`None`): **404**, com a mesma mensagem do passo 1.
3. **Compara com o mínimo** com `tem_acesso`. Não alcança: **403**.
4. Passou por tudo: devolve a tarefa, e a action segue.

### Por que a ordem das checagens importa

A ordem é: primeiro "a tarefa existe **para você**?", depois "você **pode fazer isso**?".

- **404 para quem não tem acesso nenhum.** Se um estranho recebesse 403, ele saberia que "existe uma tarefa com esse id, só não é minha". Com 404, a resposta é idêntica à de um id que não existe: ele não consegue nem descobrir que a tarefa existe. A API nunca revela a existência de uma tarefa a quem não pode vê-la.
- **403 só para quem já enxerga a tarefa.** Uma convidada com leitura já sabe que a tarefa existe (ela a vê). Esconder com 404 não protegeria nada e ainda confundiria: "como assim não encontrada, se eu acabei de abrir?". Para ela, a resposta honesta é 403: "existe, mas você não tem permissão para essa ação".

Se a ordem fosse invertida (checar o nível antes de checar se há algum acesso), um estranho receberia 403 e a existência da tarefa vazaria.

Centralizar tudo nesta função também evita esquecer a checagem em alguma rota: a action recebe a tarefa já autorizada.

### Nível mínimo de cada action

| Action | Rota | Nível mínimo | Quem passa |
|---|---|---|---|
| get_task | GET /tasks/{id} | leitura | dona, edição, leitura |
| task_update | PATCH /tasks/{id} | edicao | dona, edição |
| task_edit | PATCH /tasks/{id}/status | edicao | dona, edição |
| subtask_create | POST /tasks/{id}/subtasks | edicao | dona, edição |
| subtask_update | PATCH /tasks/{id}/subtasks/{sub_id} | edicao | dona, edição |
| subtask_delete | DELETE /tasks/{id}/subtasks/{sub_id} | edicao | dona, edição |
| task_delete | DELETE /tasks/{id} | dono | só a dona |
| task_share | POST /tasks/{id}/compartilhamentos | dono | só a dona |
| task_unshare | DELETE /tasks/{id}/compartilhamentos/{user_id} | dono | só a dona |
| task_restore | POST /tasks/{id}/restore | só a dona, com consulta própria | só a dona |

O restore não usa `buscar_tarefa_com_acesso` porque essa função só encontra tarefas fora da lixeira, e o restore precisa justamente de uma que está na lixeira. A consulta própria dele filtra `owner_id == str(user.id)`, então para convidados a resposta é 404 (e não 403): a tarefa excluída simplesmente não existe para eles.

## POST /tasks/{id}/compartilhamentos - Compartilhar (task_share)

| Método | Caminho | Quem pode | Corpo | Respostas |
|---|---|---|---|---|
| POST | /tasks/{id}/compartilhamentos | só a dona | `{"email": "...", "permissao": "leitura" ou "edicao"}` | 200 tarefa com a lista atualizada; 400 tentando compartilhar consigo mesma; 401 sem token; 403 convidada (mesmo com edição); 404 tarefa sem acesso/inexistente, ou e-mail sem conta; 422 e-mail mal formatado, permissão inválida ou id inválido |

### Como funciona (passo a passo)

```python
# app/modules/tasks/actions/task_share.py
tarefa = await buscar_tarefa_com_acesso(id, user, "dono")
convidado = await db.find_one(Model=User, query=User.email == dados.email)
if convidado is None:
    raise HTTPException(status_code=404, detail="Usuário não encontrado")

convidado_id = str(convidado.id)
if convidado_id == tarefa.owner_id:
    raise HTTPException(status_code=400, detail="Não é possível compartilhar uma tarefa com você mesmo")

tarefa.compartilhamentos = [c for c in tarefa.compartilhamentos if c.user_id != convidado_id]
tarefa.compartilhamentos.append(Compartilhamento(user_id=convidado_id, permissao=dados.permissao))

await db.save(tarefa)
return tarefa
```

1. Exige o degrau "dono": uma convidada com edição não pode convidar outras pessoas.
2. Procura a convidada pelo e-mail na coleção de usuários. Não existe conta com esse e-mail: **404** "Usuário não encontrado".
3. Converte o id dela para texto. Se for a própria dona: **400**. A dona já tem acesso total; colocá-la na própria lista não faria sentido e ainda causaria confusão (ela apareceria como "leitura" na própria tarefa). É um dado inválido, por isso 400 (Bad Request).
4. **Upsert** da convidada na lista (explicado abaixo).
5. Salva e devolve a tarefa inteira.

### O upsert: filtrar e depois acrescentar

"Upsert" é a junção de update + insert: atualizar se já existe, inserir se não existe.

Exemplo: Ana já compartilhou com a Maria como leitura e agora quer mudar para edição. Se o código só fizesse o `append`, a Maria apareceria **duas vezes** na lista, uma com cada permissão. Por isso:

1. A primeira linha é uma list comprehension com filtro: "fique com todos os compartilhamentos, **exceto** o da Maria". Se a Maria não estava na lista, nada muda.
2. A segunda linha coloca a Maria uma única vez, com a permissão nova.

Resultado: compartilhar de novo atualiza a permissão, sem nunca duplicar.

### Por que 200, e não 201

```python
# app/modules/tasks/routers/main_routers.py
# 200 (e não 201) porque compartilhar de novo com a mesma pessoa só atualiza a permissão (upsert):
# nem sempre algo novo é criado.
```

### Testes que cobrem

`test_dono_compartilha_tarefa`, `test_compartilhar_de_novo_atualiza_sem_duplicar`, `test_compartilhar_consigo_mesma_retorna_400`, `test_compartilhar_com_email_inexistente_retorna_404`, `test_quem_edita_nao_pode_compartilhar` (403), `test_estranho_nao_pode_compartilhar` (404).

Os dois últimos fazem o **mesmo** pedido (B tentando compartilhar a tarefa de A), mudando só o acesso de B. Juntos, eles protegem a ordem das checagens: com edição, 403; sem acesso nenhum, 404.

## DELETE /tasks/{id}/compartilhamentos/{user_id} - Descompartilhar (task_unshare)

| Método | Caminho | Quem pode | Parâmetros | Respostas |
|---|---|---|---|---|
| DELETE | /tasks/{id}/compartilhamentos/{user_id} | só a dona | id da tarefa; user_id da convidada | 204 sem corpo (inclusive se a pessoa não estava na lista); 400 o user_id é o da própria dona; 401; 403 convidada; 404 tarefa sem acesso/inexistente; 422 id da tarefa inválido |

### Como funciona (passo a passo)

```python
# app/modules/tasks/actions/task_unshare.py
tarefa = await buscar_tarefa_com_acesso(id, user, "dono")
if user_id == tarefa.owner_id:
    raise HTTPException(status_code=400, detail="A dona da tarefa não pode ser removida")
tarefa.compartilhamentos = [c for c in tarefa.compartilhamentos if c.user_id != user_id]
await db.save(tarefa)
```

1. Exige o degrau "dono".
2. Se o `user_id` da URL é o da própria dona: **400**.
3. Filtra a lista: "fique com todos, exceto essa pessoa". É a mesma linha do primeiro passo do upsert; aqui ela é a operação inteira (ninguém entra, então não há `append`).
4. Salva. Sem return: a rota responde **204**.

### Por que é idempotente

"Idempotente" quer dizer: repetir o mesmo pedido sempre dá o mesmo resultado. Se a pessoa não estava na lista, o filtro não muda nada e a resposta continua 204. O resultado desejado ("essa pessoa não tem acesso") é verdade depois de qualquer número de chamadas. Isso também facilita a vida do cliente: se a conexão cair e ele repetir o pedido, não recebe um erro sem sentido.

### A história real do 400 para a dona

Pela regra de idempotência, remover a dona daria 204: ela não está na lista (o acesso dela vem do `owner_id`), então o filtro não mudaria nada. Tecnicamente "funcionaria".

O 400 foi acrescentado por causa de um erro real nos testes manuais: ao testar o descompartilhar, o id da própria dona foi usado por engano no lugar do id da convidada. A API respondeu **204**, parecia ter dado certo, mas a convidada continuava com acesso. O 204 **escondeu o engano**.

A lição: idempotência é boa para pedidos que fazem sentido. "Remover a dona da própria tarefa" nunca faz sentido e quase certamente é um engano de quem chamou. Responder 400 deixa o erro visível na hora, em vez de fingir sucesso.

### Testes que cobrem

`test_dono_descompartilha_tarefa` (204 e a lista volta vazia; o id de B vem da resposta do compartilhamento), `test_nao_pode_remover_a_dona` (400), `test_descompartilhada_perde_o_acesso` (depois de removida, B volta a receber 404).

## GET /tasks/compartilhadas - Tarefas compartilhadas comigo (get_shared_tasks)

| Método | Caminho | Quem pode | Parâmetros | Respostas |
|---|---|---|---|---|
| GET | /tasks/compartilhadas | qualquer usuário logado | pagina (padrão 1, mínimo 1), por_pagina (padrão 10, de 1 a 100) | 200 objeto paginado; 401; 422 paginação inválida |

### Como funciona

```python
# app/modules/tasks/actions/get_shared_tasks.py
return await db.find_many(
    Model=Task,
    query=and_(
        Task.compartilhamentos.user_id == str(user.id),
        Task.deletado_em == None,
    ),
    paginate=True,
    current_page=pagina,
    docs_per_page=por_pagina,
)
```

1. Busca as tarefas em que o usuário logado aparece na lista de compartilhamentos e que não estão na lixeira.
2. Responde paginado, no mesmo formato da listagem principal: `{current_page, page_quantity, docs_quantity, docs}` (documento 06).

### Notação de ponto numa lista

`Task.compartilhamentos.user_id == str(user.id)` é transformado pelo pyodmongo na consulta do Mongo `{"compartilhamentos.user_id": "<id>"}`. Essa é a **notação de ponto** do Mongo: "entre no campo `compartilhamentos` e olhe o `user_id`". Como `compartilhamentos` é uma lista, o Mongo dá match se **qualquer** item da lista tiver esse `user_id`.

Compare as duas formas de "procurar alguém numa lista" do módulo:

| Onde | Quem procura | Por quê |
|---|---|---|
| nivel_de_acesso (rules.py) | um `for` em Python | a tarefa já está na memória (foi buscada pelo id); é só percorrer uma lista pequena |
| get_shared_tasks | o próprio banco (notação de ponto) | a pergunta é "quais tarefas, entre todas, me incluem?". Buscar todas as tarefas para filtrar em Python seria lento e impossível de paginar direito |

### Por que não há filtro de dona, de propósito

```python
# app/modules/tasks/actions/get_shared_tasks.py
# Aqui NÃO há filtro por owner_id, de propósito: as tarefas buscadas são de outras pessoas.
# Quem garante a segurança é a própria condição abaixo (só vem tarefa em que eu estou na lista).
```

Na listagem principal, `owner_id == eu` é a condição de segurança. Aqui as tarefas são de **outras** pessoas, então esse filtro devolveria nada. A segurança vem da própria condição: só aparecem tarefas em que eu estou na lista.

Consequências:

- a dona não vê a própria tarefa nesta lista (ela nunca está na própria lista de compartilhamentos; aliás, o 400 do task_share garante isso);
- a tarefa compartilhada não aparece na listagem principal da convidada (lá o filtro é `owner_id == eu`);
- tarefa que a dona excluiu some também desta lista (`deletado_em == None`).

### Testes que cobrem

`test_compartilhada_aparece_para_a_convidada`, `test_dona_nao_ve_a_propria_tarefa_nas_compartilhadas`, `test_compartilhada_nao_aparece_na_lista_principal_da_convidada`, `test_tarefa_apagada_some_das_compartilhadas`.

## Cenário completo: Ana, Maria, João e Pedro

Ana cria a tarefa "Planejar viagem" e compartilha:

- com a Maria, permissão **edicao**;
- com o João, permissão **leitura**;
- o Pedro não foi convidado (estranho).

A lista de compartilhamentos fica com Maria (edicao) e João (leitura). Supondo pedidos válidos em formato e a tarefa ativa (fora da lixeira), cada pessoa recebe:

| Rota | Ana (dona) | Maria (edição) | João (leitura) | Pedro (estranho) |
|---|---|---|---|---|
| GET /tasks/{id} | 200 | 200 | 200 | 404 |
| PATCH /tasks/{id} | 200 | 200 | 403 | 404 |
| PATCH /tasks/{id}/status | 200 | 200 | 403 | 404 |
| POST /tasks/{id}/subtasks | 201 | 201 | 403 | 404 |
| PATCH /tasks/{id}/subtasks/{sub_id} | 200 | 200 | 403 | 404 |
| DELETE /tasks/{id}/subtasks/{sub_id} | 204 | 204 | 403 | 404 |
| POST /tasks/{id}/compartilhamentos | 200 | 403 | 403 | 404 |
| DELETE /tasks/{id}/compartilhamentos/{user_id} | 204 | 403 | 403 | 404 |
| DELETE /tasks/{id} | 204 | 403 | 403 | 404 |
| GET /tasks/ (aparece na lista?) | sim | não | não | não |
| GET /tasks/compartilhadas (aparece?) | não | sim | sim | não |

Observações sobre a tabela:

- Os 403 e 404 vêm antes de qualquer outra regra. Por exemplo, se a Maria tentar finalizar a tarefa ainda "nao iniciado", ela passa pela permissão e recebe o 409 da tabela de transições; o João recebe 403 antes de chegar nisso.
- No POST de compartilhar, os casos da Ana também podem dar 400 (o e-mail é o dela) ou 404 (e-mail sem conta).
- Depois que a Ana exclui a tarefa (soft delete): todos recebem 404 em todas as rotas com `{id}`, a tarefa some das compartilhadas da Maria e do João, e só a Ana consegue POST /tasks/{id}/restore (200). Para Maria, João e Pedro, o restore dá 404.
- Se a Ana remover o João (DELETE .../compartilhamentos/{id do João}), o João passa a receber 404 em tudo, igual ao Pedro.
- Se a Ana compartilhar de novo com o João como edicao, ele passa a ter as mesmas respostas da Maria, e continua aparecendo uma única vez na lista.
- Se a Ana finalizar a tarefa e ela for recorrente, a próxima ocorrência nasce sem compartilhamentos: Maria e João não a veem até a Ana compartilhar de novo (documento 07).

## Testes que cobrem (lista completa)

Regras puras, em tests/utils/test_rules.py:

- `test_dono_tem_acesso_de_dono`
- `test_compartilhamento_tem_a_permissao_da_lista`
- `test_estranho_nao_tem_acesso`
- `test_edicao_pode_ler`
- `test_leitura_nao_pode_editar`
- `test_edicao_nao_pode_o_que_so_o_dono_pode`

Compartilhar e descompartilhar (C4.4, commit "test: Adiciona testes de compartilhamento de tarefas"), em tests/utils/test_tasks_api.py:

- `test_dono_compartilha_tarefa`
- `test_compartilhar_de_novo_atualiza_sem_duplicar`
- `test_compartilhar_consigo_mesma_retorna_400`
- `test_compartilhar_com_email_inexistente_retorna_404`
- `test_quem_edita_nao_pode_compartilhar`
- `test_estranho_nao_pode_compartilhar`
- `test_dono_descompartilha_tarefa`
- `test_nao_pode_remover_a_dona`

Permissões aplicadas às rotas (C5.2, commit "test: Adiciona testes de permissões de tarefas compartilhadas"):

- `test_leitura_pode_ver_a_tarefa`
- `test_leitura_nao_pode_editar`
- `test_leitura_nao_pode_adicionar_subtarefa`
- `test_edicao_pode_editar`
- `test_edicao_pode_mudar_status`
- `test_edicao_nao_pode_apagar`
- `test_descompartilhada_perde_o_acesso`

Lista de compartilhadas (C6.3, commit "feat: Adiciona listagem de tarefas compartilhadas comigo"):

- `test_compartilhada_aparece_para_a_convidada`
- `test_dona_nao_ve_a_propria_tarefa_nas_compartilhadas`
- `test_compartilhada_nao_aparece_na_lista_principal_da_convidada`
- `test_tarefa_apagada_some_das_compartilhadas`

Também protege o 404 para quem não tem acesso: `test_outro_usuario_nao_acessa_tarefa_pelo_id`.

## Resumo em 5 pontos

- Cada tarefa tem uma dona (`owner_id`) e uma lista embutida `compartilhamentos` com `user_id` e `permissao` ("leitura" ou "edicao"). O banco guarda o id (que nunca muda); a requisição de compartilhar usa o e-mail (que a dona conhece).
- Os níveis são uma escada, leitura 1 < edicao 2 < dono 3: `nivel_de_acesso` descobre o degrau (dona primeiro, depois a lista) e `tem_acesso` compara com `>=`.
- `buscar_tarefa_com_acesso` checa nesta ordem: existe e você enxerga? (senão 404, sem revelar que a tarefa existe) e depois você pode fazer isso? (senão 403). Ver exige leitura; editar, status e subtarefas exigem edição; excluir, compartilhar e descompartilhar exigem dono; o restore tem consulta própria, só da dona.
- Compartilhar é um upsert (filtra a pessoa e acrescenta de novo), responde 200, dá 404 para e-mail sem conta e 400 para a própria dona. Descompartilhar é idempotente (204), mas dá 400 para a dona, porque um 204 já escondeu um engano real nos testes manuais.
- GET /tasks/compartilhadas usa a notação de ponto `compartilhamentos.user_id` (o banco procura em qualquer item da lista), não filtra por dona de propósito, ignora a lixeira e responde paginado no mesmo formato da listagem.

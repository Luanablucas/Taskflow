# Testes da API de tarefas: isolamento entre usuários, status, validações, edição, subtarefas,
# lixeira (soft delete), filtros/busca/ordenação/paginação, índice, estatísticas, recorrência e compartilhamento.
# Todos usam o client do conftest e o banco de testes; drop_tasks limpa a coleção de tarefas antes e depois.
import pytest
from datetime import datetime, timezone, timedelta
from bson import ObjectId
from app.core.database import db
from app.modules.tasks.models.task import Task

# Datas relativas a "agora", calculadas uma vez quando o arquivo é carregado.
# Usar datas relativas (e não fixas, como 2026-06-15) faz os testes continuarem valendo no futuro:
# AMANHA, DEPOIS e LONGE estão sempre no futuro, ONTEM sempre no passado.
# O .isoformat() transforma a data em texto, que é o formato que vai no JSON da requisição.
ONTEM =  (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
AMANHA = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()
DEPOIS = (datetime.now(timezone.utc) + timedelta(days=2)).isoformat()
LONGE =  (datetime.now(timezone.utc) + timedelta(days=7)).isoformat()

# --- Isolamento entre usuários ---
# Cada pessoa só vê e mexe nas próprias tarefas.
# Sem token, nem a lista abre: 401.
@pytest.mark.asyncio
async def test_listar_tarefas_sem_token_retorna_401(client, drop_users):
    response = await client.get("/tasks/")
    assert response.status_code == 401

# A dona vê a tarefa que criou.
@pytest.mark.asyncio
async def test_dono_ve_tarefas(client, headers_a, drop_users, drop_tasks):
    # Cria uma tarefa para o usuário A
    task_data = {"titulo": "Tarefa do Usuário A", "descricao": "Descrição da tarefa A", "data_inicio": AMANHA, "data_termino": DEPOIS, "nivel_prioridade": "alta"}
    response = await client.post("/tasks/", json=task_data, headers=headers_a)
    assert response.status_code == 201

    # Lista as tarefas do usuário A
    response = await client.get("/tasks/", headers=headers_a)
    assert response.status_code == 200
    tasks = response.json()["docs"]
    assert len(tasks) == 1
    assert tasks[0]["titulo"] == "Tarefa do Usuário A"

# B não vê as tarefas de A na listagem.
@pytest.mark.asyncio
async def test_outro_usuario_nao_ve_tarefas(client, headers_a, headers_b, drop_users, drop_tasks):
    # Cria uma tarefa para o usuário A
    task_data = {"titulo": "Tarefa do Usuário A", "descricao": "Descrição da tarefa A", "data_inicio": AMANHA, "data_termino": DEPOIS, "nivel_prioridade": "alta"}
    response = await client.post("/tasks/", json=task_data, headers=headers_a)
    assert response.status_code == 201

    # Lista as tarefas do usuário B (que não criou nenhuma tarefa)
    response = await client.get("/tasks/", headers=headers_b)
    assert response.status_code == 200
    tasks = response.json()["docs"]
    assert len(tasks) == 0  # Usuário B não deve ver tarefas do usuário A   

# B também não consegue ler, mudar ou apagar a tarefa de A pelo id. A resposta é 404 (e não 403)
# para não revelar que a tarefa existe. No fim, A confere que nada mudou (status ainda "nao iniciado").
@pytest.mark.asyncio
async def test_outro_usuario_nao_acessa_tarefa_pelo_id(client, headers_a, headers_b, drop_users, drop_tasks):
    # Cria uma tarefa para o usuário A
    task_data = {"titulo": "Tarefa do Usuário A", "descricao": "Descrição da tarefa A", "data_inicio": AMANHA, "data_termino": DEPOIS, "nivel_prioridade": "alta"}
    response = await client.post("/tasks/", json=task_data, headers=headers_a)
    assert response.status_code == 201
    task_id = response.json()["id"]

    # Tenta acessar a tarefa do usuário A com o usuário B
    response = await client.get(f"/tasks/{task_id}", headers=headers_b)
    assert response.status_code == 404  # Usuário B não deve conseguir acessar a tarefa do usuário A

    response = await client.patch(f"/tasks/{task_id}/status", params={"status": "em andamento"}, headers=headers_b)
    assert response.status_code == 404  # Usuário B não deve conseguir editar a tarefa do usuário A

    response = await client.delete(f"/tasks/{task_id}", headers=headers_b)
    assert response.status_code == 404  # Usuário B não deve conseguir deletar a tarefa do usuário A

    response = await client.get(f"/tasks/{task_id}", headers=headers_a)
    assert response.status_code == 200  # Usuário A deve conseguir acessar sua própria tarefa   
    assert response.json()["status"] == "nao iniciado"

# --- Status ---
# As regras de transição são testadas sem banco no test_rules.py; aqui é a mesma regra passando pela API.
# nao iniciado -> em andamento é permitido: 200.
@pytest.mark.asyncio
async def test_transicao_valida_retorna_200(client, headers_a, drop_tasks):
    task_data = {"titulo": "Tarefa", "descricao": "Descrição",  "data_inicio": AMANHA, "data_termino": DEPOIS, "nivel_prioridade": "alta"}
    response = await client.post("/tasks/", json=task_data, headers=headers_a)
    task_id = response.json()["id"]

    response = await client.patch(f"/tasks/{task_id}/status", params={"status": "em andamento"}, headers=headers_a)
    assert response.status_code == 200
    assert response.json()["status"] == "em andamento"

# Pular etapa (nao iniciado -> finalizado) é proibido: 409.
@pytest.mark.asyncio
async def test_transicao_invalida_retorna_409(client, headers_a, drop_tasks):
    task_data = {"titulo": "Tarefa", "descricao": "Descrição", "data_inicio": AMANHA, "data_termino": DEPOIS, "nivel_prioridade": "alta"}
    response = await client.post("/tasks/", json=task_data, headers=headers_a)
    task_id = response.json()["id"]
    
    response = await client.patch(f"/tasks/{task_id}/status", params={"status": "finalizado"}, headers=headers_a)
    assert response.status_code == 409

# --- Validações na criação ---
# Dados inválidos voltam 422: término no passado, título curto, tags demais.
@pytest.mark.asyncio
async def test_data_termino_no_passado_retorna_422(client, headers_a, drop_tasks):
    task_data = {"titulo": "Tarefa", "descricao": "Descrição", "data_inicio": ONTEM, "data_termino": ONTEM, "nivel_prioridade": "alta"}
    response = await client.post("/tasks/", json=task_data, headers=headers_a)
    assert response.status_code == 422

# Título com menos de 3 caracteres: 422.
@pytest.mark.asyncio
async def test_titulo_curto_retorna_422(client, headers_a, drop_tasks):
    task_data = {"titulo": "ab", "descricao": "Descrição", "data_inicio": AMANHA, "data_termino": DEPOIS, "nivel_prioridade": "alta"}
    response = await client.post("/tasks/", json=task_data, headers=headers_a)
    assert response.status_code == 422

# Limite de tags: o model aceita no máximo 5 (max_length=5).
# O título é válido de propósito: assim, o único motivo possível para o 422 é a quantidade de tags.
@pytest.mark.asyncio
async def test_maximo_cinco_tags(client, headers_a, drop_tasks):
    task_data = {"titulo": "Tarefa", "descricao": "Descrição", "data_inicio": AMANHA, "data_termino": DEPOIS, "nivel_prioridade": "alta", "tags": ["trabalho", "estudo", "livros", "casa", "contas", "amigos", "familia"]}
    response = await client.post("/tasks/", json=task_data, headers=headers_a)
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", "tags"]

# O outro lado da fronteira: exatamente 5 tags é permitido.
@pytest.mark.asyncio
async def test_cinco_tags_retorna_201(client, headers_a, drop_tasks):
    task_data = {"titulo": "Tarefa", "descricao": "Descrição", "data_inicio": AMANHA, "data_termino": DEPOIS, "nivel_prioridade": "alta", "tags": ["trabalho", "estudo", "livros", "casa", "contas"]}
    response = await client.post("/tasks/", json=task_data, headers=headers_a)
    assert response.status_code == 201

# Tag em maiúscula é aceita (201): o model converte as tags para minúsculas em vez de recusar.
@pytest.mark.asyncio
async def test_tag_maiuscula_retorna_201(client, headers_a, drop_tasks):
    task_data = {"titulo": "Tarefa", "descricao": "Descrição", "data_inicio": AMANHA, "data_termino": DEPOIS, "nivel_prioridade": "alta", "tags": ["trabalho", "ESTUDO"]}
    response = await client.post("/tasks/", json=task_data, headers=headers_a)
    assert response.status_code == 201

# Ao finalizar, a API preenche concluida_em sozinha. Antes precisa passar por "em andamento".
@pytest.mark.asyncio 
async def test_finalizar_tarefa_preenche_concluida_em(client, headers_a, drop_tasks):
    task_data = {"titulo": "Tarefa", "descricao": "Descrição", "data_inicio": AMANHA, "data_termino": DEPOIS, "nivel_prioridade": "alta", "tags": ["trabalho", "ESTUDO"]}
    response = await client.post("/tasks/", json=task_data, headers=headers_a)
    task_id = response.json()["id"]

    await client.patch(f"/tasks/{task_id}/status", params={"status": "em andamento"}, headers=headers_a)

    response = await client.patch(f"/tasks/{task_id}/status", params={"status": "finalizado"}, headers=headers_a)
    assert response.status_code == 200
    assert response.json()["concluida_em"] is not None #Confere que o campo foi preenchido

# --- Edição (PATCH /tasks/{id}) ---
# PATCH muda só os campos enviados; o resto continua igual.
@pytest.mark.asyncio
async def test_editar_titulo(client, headers_a, drop_tasks):
    task_data = {"titulo": "Tarefa", "descricao": "Descrição", "data_inicio": AMANHA, "data_termino": DEPOIS, "nivel_prioridade": "alta"}
    response = await client.post("/tasks/", json=task_data, headers=headers_a)
    task_id = response.json()["id"]

    response = await client.patch(f"/tasks/{task_id}", json={"titulo": "Novo"}, headers=headers_a)
    assert response.status_code == 200
    assert response.json()["titulo"] == "Novo"
    assert response.json()["descricao"] == "Descrição"   # o que não foi enviado continua igual

# Término antes do início também é recusado na edição (422): a data nova é comparada com a que já estava salva.
@pytest.mark.asyncio
async def test_editar_termino_antes_do_inicio_retorna_422(client, headers_a, drop_tasks):
    task_data = {"titulo": "Tarefa", "descricao": "Descrição", "data_inicio": DEPOIS, "data_termino": DEPOIS, "nivel_prioridade": "alta"}
    response = await client.post("/tasks/", json=task_data, headers=headers_a)
    task_id = response.json()["id"]

    response = await client.patch(f"/tasks/{task_id}", json={"data_termino": AMANHA}, headers=headers_a)
    assert response.status_code == 422


# Tarefa finalizada não pode ser editada: 409.
@pytest.mark.asyncio
async def test_editar_tarefa_finalizada_retorna_409(client, headers_a, drop_tasks):
    task_data = {"titulo": "Tarefa", "descricao": "Descrição", "data_inicio": AMANHA, "data_termino": DEPOIS, "nivel_prioridade": "alta"}
    response = await client.post("/tasks/", json=task_data, headers=headers_a)
    task_id = response.json()["id"]

    await client.patch(f"/tasks/{task_id}/status", params={"status": "em andamento"}, headers=headers_a)
    await client.patch(f"/tasks/{task_id}/status", params={"status": "finalizado"}, headers=headers_a)

    response = await client.patch(f"/tasks/{task_id}", json={"titulo": "Novo"}, headers=headers_a)
    assert response.status_code == 409

# --- Subtarefas ---
# Protege a regra "só finaliza quando todas as subtarefas estão concluídas".
# Adicionar subtarefa: 201, e ela aparece na lista da tarefa.
@pytest.mark.asyncio
async def test_adicionar_subtarefa_retorna_201(client, headers_a, drop_tasks):
    task_data = {"titulo": "Tarefa", "descricao": "Descrição", "data_inicio": AMANHA, "data_termino": DEPOIS, "nivel_prioridade": "alta"}
    response = await client.post("/tasks/", json=task_data, headers=headers_a)
    task_id = response.json()["id"]

    response = await client.post(f"/tasks/{task_id}/subtasks", json={"titulo": "Passo 1"}, headers=headers_a)
    assert response.status_code == 201
    assert len(response.json()["subtarefas"]) == 1

# Com subtarefa aberta, finalizar dá 409.
@pytest.mark.asyncio
async def test_finalizar_com_subtarefa_aberta_retorna_409(client, headers_a, drop_tasks):
    task_data = {"titulo": "Tarefa", "descricao": "Descrição", "data_inicio": AMANHA, "data_termino": DEPOIS, "nivel_prioridade": "alta"}
    response = await client.post("/tasks/", json=task_data, headers=headers_a)
    task_id = response.json()["id"]

    await client.post(f"/tasks/{task_id}/subtasks", json={"titulo": "Passo 1"}, headers=headers_a)
    await client.patch(f"/tasks/{task_id}/status", params={"status": "em andamento"}, headers=headers_a)

    response = await client.patch(f"/tasks/{task_id}/status", params={"status": "finalizado"}, headers=headers_a)
    assert response.status_code == 409

# Depois de marcar a subtarefa como concluída, finalizar passa (200).
@pytest.mark.asyncio
async def test_concluir_subtarefa_libera_finalização(client, headers_a, drop_tasks):
    task_data = {"titulo": "Tarefa", "descricao": "Descrição", "data_inicio": AMANHA, "data_termino": DEPOIS, "nivel_prioridade": "alta"}
    response = await client.post("/tasks/", json=task_data, headers=headers_a)
    task_id = response.json()["id"]

    response =  await client.post(f"/tasks/{task_id}/subtasks", json={"titulo": "Passo 1"}, headers=headers_a)
    sub_id = response.json()["subtarefas"][0]["id"]
 
    response = await client.patch(f"/tasks/{task_id}/subtasks/{sub_id}", json={"concluida": True}, headers=headers_a)
    assert response.status_code == 200
    
    await client.patch(f"/tasks/{task_id}/status", params={"status": "em andamento"}, headers=headers_a)
    response = await client.patch(f"/tasks/{task_id}/status", params={"status": "finalizado"}, headers=headers_a)
    assert response.status_code == 200

# Remover subtarefa: 204 (sucesso, sem corpo na resposta).
@pytest.mark.asyncio 
async def test_remover_subtarefa_retorna_204(client, headers_a, drop_tasks):
    task_data = {"titulo": "Tarefa", "descricao": "Descrição", "data_inicio": AMANHA, "data_termino": DEPOIS, "nivel_prioridade": "alta"}
    response = await client.post("/tasks/", json=task_data, headers=headers_a)
    task_id = response.json()["id"]

    response = await client.post(f"/tasks/{task_id}/subtasks", json={"titulo": "Passo 1"}, headers=headers_a)
    sub_id = response.json()["subtarefas"][0]["id"]

    response = await client.delete(f"/tasks/{task_id}/subtasks/{sub_id}", headers=headers_a)
    assert response.status_code == 204

# Id de subtarefa que não existe: 404.
@pytest.mark.asyncio 
async def test_subtarefa_inexistente_retorna_404(client, headers_a, drop_tasks):
    task_data = {"titulo": "Tarefa", "descricao": "Descrição", "data_inicio": AMANHA, "data_termino": DEPOIS, "nivel_prioridade": "alta"}
    response = await client.post("/tasks/", json=task_data, headers=headers_a)
    task_id = response.json()["id"]

    response = await client.patch(f"/tasks/{task_id}/subtasks/naoexiste", json={"concluida": True}, headers=headers_a)
    assert response.status_code == 404

# --- Lixeira (soft delete) ---
# Apagar não remove do banco: só preenche deletado_em. A tarefa some da lista e do GET,
# mas pode voltar com o restore.
# Tarefa apagada não aparece mais na listagem.
@pytest.mark.asyncio
async def test_tarefa_apagada_some_da_lista(client, headers_a, drop_tasks):
    task_data = {"titulo": "Tarefa", "descricao": "Descrição", "data_inicio": AMANHA, "data_termino": DEPOIS, "nivel_prioridade": "alta", "deletado_em": None}
    response = await client.post("/tasks/", json=task_data, headers=headers_a)
    task_id = response.json()["id"]

    await client.delete(f"/tasks/{task_id}", headers=headers_a)

    response = await client.get("/tasks/", headers = headers_a)
    assert response.json()["docs"] == []

# GET pelo id de uma tarefa apagada: 404, como se não existisse.
@pytest.mark.asyncio
async def test_tarefa_apagada_retorna_404(client, headers_a, drop_tasks):
    task_data = {"titulo": "Tarefa", "descricao": "Descrição", "data_inicio": AMANHA, "data_termino": DEPOIS, "nivel_prioridade": "alta"}
    response = await client.post("/tasks/", json=task_data, headers=headers_a)
    task_id = response.json()["id"]

    response = await client.delete(f"/tasks/{task_id}", headers=headers_a)
    assert response.status_code == 204

    response = await client.get(f"/tasks/{task_id}", headers=headers_a)
    assert response.status_code == 404

# Restore traz de volta: o GET volta a dar 200.
@pytest.mark.asyncio
async def test_restore_traz_a_tarefa_de_volta(client, headers_a, drop_tasks):
    task_data = {"titulo": "Tarefa", "descricao": "Descrição", "data_inicio": AMANHA, "data_termino": DEPOIS, "nivel_prioridade": "alta"}
    response = await client.post("/tasks/", json=task_data, headers=headers_a)
    task_id = response.json()["id"]

    await client.delete(f"/tasks/{task_id}", headers=headers_a)

    response = await client.post(f"/tasks/{task_id}/restore", headers=headers_a)
    assert response.status_code == 200

    response = await client.get(f"/tasks/{task_id}", headers=headers_a)
    assert response.status_code == 200

# Restore de tarefa que não está na lixeira: 404 (não há o que restaurar).
@pytest.mark.asyncio
async def test_restore_de_tarefa_nao_apagada_retorna_404(client, headers_a, drop_tasks):
    task_data = {"titulo": "Tarefa", "descricao": "Descrição", "data_inicio": AMANHA, "data_termino": DEPOIS, "nivel_prioridade": "alta"}
    response = await client.post("/tasks/", json=task_data, headers=headers_a)
    task_id = response.json()["id"]

    response = await client.post(f"/tasks/{task_id}/restore", headers=headers_a)
    assert response.status_code == 404

# --- Filtros, busca, ordenação e paginação (GET /tasks/) ---
# Padrão dos testes: cria tarefas que passam e que não passam no filtro, e confere que só as certas voltam.
# Filtro por status: das duas tarefas, só a que foi para "em andamento" volta.
@pytest.mark.asyncio
async def test_filtrar_por_status(client, headers_a, drop_tasks):
    task_data = {"titulo": "Tarefa", "descricao": "Descrição", "data_inicio": AMANHA, "data_termino": DEPOIS, "nivel_prioridade": "alta"}
    response = await client.post("/tasks/", json=task_data, headers=headers_a)
    task_id = response.json()["id"]
    await client.post("/tasks/", json=task_data, headers=headers_a)

    await client.patch(f"/tasks/{task_id}/status", params={"status": "em andamento"}, headers=headers_a)

    response = await client.get("/tasks/", params={"status": "em andamento"}, headers=headers_a)
    assert response.status_code == 200
    assert len(response.json()["docs"]) == 1

# Filtro por prioridade.
@pytest.mark.asyncio
async def test_filtrar_por_prioridade(client, headers_a, drop_tasks):
    task_data = {"titulo": "Tarefa", "descricao": "Descrição", "data_inicio": AMANHA, "data_termino": DEPOIS, "nivel_prioridade": "alta"}
    await client.post("/tasks/", json=task_data, headers=headers_a)
    task_data["nivel_prioridade"] = "baixa"
    await client.post("/tasks/", json=task_data, headers=headers_a)
    
    response = await client.get("/tasks/", params={"prioridade": "alta"}, headers=headers_a)
    assert len(response.json()["docs"]) == 1

# Filtro por tag sem diferenciar maiúsculas: a tag foi salva como "trabalho" e o filtro "TRABALHO"
# também é convertido para minúsculas antes da busca.
@pytest.mark.asyncio
async def test_filtrar_por_tag(client, headers_a, drop_tasks):
    task_data = {"titulo": "Tarefa", "descricao": "Descrição", "data_inicio": AMANHA, "data_termino": DEPOIS, "nivel_prioridade": "alta", "tags": ["trabalho"]}
    await client.post("/tasks/", json=task_data, headers=headers_a)
    task_data["tags"] = []
    await client.post("/tasks/", json=task_data, headers=headers_a)

    response = await client.get("/tasks/", params={"tag": "TRABALHO"}, headers=headers_a)
    assert len(response.json()["docs"]) == 1

# Atrasadas: a API não deixa criar tarefa com término no passado (422), então o teste cria normalmente
# e depois muda as datas direto no banco de testes para 3 dias atrás.
# ObjectId(task_id) converte o id (texto) para o tipo que o Mongo usa no _id.
@pytest.mark.asyncio
async def test_filtrar_atrasadas(client, headers_a, drop_tasks):
    task_data = {"titulo": "Tarefa", "descricao": "Descrição", "data_inicio": AMANHA, "data_termino": DEPOIS, "nivel_prioridade": "alta"}
    response = await client.post("/tasks/", json=task_data, headers=headers_a)
    task_id = response.json()["id"]
    await client.post("/tasks/", json=task_data, headers=headers_a)

    passado = datetime.now(timezone.utc) - timedelta(days=3)
    await db._db[Task._collection].update_one(
        {"_id": ObjectId(task_id)},
        {"$set": {"data_inicio": passado, "data_termino": passado}},
    
    )

    response = await client.get("/tasks/", params={"atrasadas": True}, headers=headers_a)
    assert len(response.json()["docs"]) == 1
    assert response.json()["docs"][0]["atrasada"] is True

# Busca no título. Usa o índice de texto do Mongo ("texts"), que não diferencia maiúsculas:
# "python" encontra "Estudar Python".
@pytest.mark.asyncio
async def test_busca_no_titulo(client, headers_a, drop_tasks):
    task_data = {"titulo": "Estudar Python", "descricao": "Descrição", "data_inicio": AMANHA, "data_termino": DEPOIS, "nivel_prioridade": "alta"}
    await client.post("/tasks/", json=task_data, headers=headers_a)
    task_data["titulo"] = "Comprar pão"
    await client.post("/tasks/", json=task_data, headers=headers_a)

    response = await client.get("/tasks/", params={"busca": "python"}, headers=headers_a)
    assert len(response.json()["docs"]) == 1
    assert response.json()["docs"][0]["titulo"] == "Estudar Python"

# A busca também olha a descrição: "código" encontra "Revisar Código".
@pytest.mark.asyncio
async def test_busca_na_descricao(client, headers_a, drop_tasks):
    task_data = {"titulo": "Estudar Python", "descricao": "Revisar Código", "data_inicio": AMANHA, "data_termino": DEPOIS, "nivel_prioridade": "alta"}
    await client.post("/tasks/", json=task_data, headers=headers_a)
    task_data["descricao"] = "Lavar a louça"
    await client.post("/tasks/", json=task_data, headers=headers_a)

    response = await client.get("/tasks/", params={"busca": "código"}, headers=headers_a)
    assert len(response.json()["docs"]) == 1

# Ordenação por data_termino crescente: a de prazo mais perto vem primeiro, mesmo tendo sido criada depois.
@pytest.mark.asyncio
async def test_ordem_crescente(client, headers_a, drop_tasks):
    task_data = {"titulo": "Longe", "descricao": "Revisar Código", "data_inicio": AMANHA, "data_termino": LONGE, "nivel_prioridade": "alta"}
    await client.post("/tasks/", json=task_data, headers=headers_a)
    task_data["titulo"] = "Perto"
    task_data["data_termino"] = DEPOIS
    await client.post("/tasks/", json=task_data, headers=headers_a)

    response = await client.get("/tasks/", params={"ordenar": "data_termino"}, headers=headers_a)
    assert response.json()["docs"][0]["titulo"] == "Perto"

# Com ordem=desc, a de prazo mais longe vem primeiro.
@pytest.mark.asyncio
async def test_ordenar_decrescente(client, headers_a, drop_tasks):
    task_data = {"titulo": "Perto", "descricao": "Descrição", "data_inicio": AMANHA, "data_termino": DEPOIS, "nivel_prioridade": "alta"}
    await client.post("/tasks/", json=task_data, headers=headers_a)
    task_data["titulo"] = "Longe"
    task_data["data_termino"] = LONGE
    await client.post("/tasks/", json=task_data, headers=headers_a)

    response = await client.get("/tasks/", params={"ordenar": "data_termino", "ordem": "desc"}, headers=headers_a)
    assert response.json()["docs"][0]["titulo"] == "Longe"

# Paginação: 3 tarefas com 2 por página = 2 páginas (page_quantity), e a primeira traz 2.
# Obs.: o "por_pagina" dentro do task_data não faz nada na criação (campo a mais é ignorado);
# o que vale é o params do GET.
@pytest.mark.asyncio 
async def test_primeira_pagina(client, headers_a, drop_tasks):
    task_data = {"titulo": "Perto", "descricao": "Descrição", "data_inicio": AMANHA, "data_termino": DEPOIS, "nivel_prioridade": "alta", "por_pagina":2}
    for _ in range(3):
        await client.post("/tasks/", json=task_data, headers=headers_a)

    response = await client.get("/tasks/", params={"por_pagina": 2}, headers=headers_a)
    assert len(response.json()["docs"]) == 2
    assert response.json()["page_quantity"] == 2
    
# A segunda página traz só a tarefa que sobrou.
@pytest.mark.asyncio 
async def test_segunda_pagina(client, headers_a, drop_tasks):
    task_data = {"titulo": "Perto", "descricao": "Descrição", "data_inicio": AMANHA, "data_termino": DEPOIS, "nivel_prioridade": "alta", "por_pagina":2}
    for _ in range(3):
        await client.post("/tasks/", json=task_data, headers=headers_a)

    response = await client.get("/tasks/", params={"por_pagina": 2, "pagina": 2}, headers=headers_a)
    assert len(response.json()["docs"]) == 1

# --- Índice ---
# Confere que o índice composto "owner_status_termino" (owner_id + status + data_termino) existe no Mongo.
# Índice deixa as buscas mais rápidas; o teste garante que ele não suma sem ninguém perceber.
# index_information() devolve os índices da coleção, pelo nome.
@pytest.mark.asyncio 
async def test_indice_composto_criado(client, headers_a, drop_tasks):
    task_data = {"titulo": "Tarefa", "descricao": "Descrição", "data_inicio": AMANHA, "data_termino": DEPOIS, "nivel_prioridade": "alta"}
    await client.post("/tasks/", json=task_data, headers=headers_a)

    indices = await db._db[Task._collection].index_information()
    assert "owner_status_termino" in indices

# --- Estatísticas (GET /tasks/stats) ---
# Contagens por status, por prioridade, total e atrasadas. Os valores sem tarefa aparecem com 0.
@pytest.mark.asyncio
async def test_stats_conta_por_status(client, headers_a, drop_tasks):
    task_data = {"titulo": "Tarefa", "descricao": "Descrição", "data_inicio": AMANHA, "data_termino": DEPOIS, "nivel_prioridade": "alta"}
    response = await client.post("/tasks/", json=task_data, headers=headers_a)
    task_id = response.json()["id"]
    await client.post("/tasks/", json=task_data, headers=headers_a)
    await client.post("/tasks/", json=task_data, headers=headers_a)

    await client.patch(f"/tasks/{task_id}/status", params={"status": "em andamento"}, headers=headers_a)

    response = await client.get("/tasks/stats", headers=headers_a)
    assert response.status_code == 200
    assert response.json()["por_status"] == {"nao iniciado": 2, "em andamento": 1, "finalizado": 0}

# As estatísticas também respeitam o isolamento: B não conta as tarefas de A.
@pytest.mark.asyncio
async def test_stats_nao_conta_tarefas_de_outro_usuario(client, headers_a, headers_b, drop_tasks):
    task_data = {"titulo": "Tarefa", "descricao": "Descrição", "data_inicio": AMANHA, "data_termino": DEPOIS, "nivel_prioridade": "alta"}
    await client.post("/tasks/", json=task_data, headers=headers_a)
    await client.post("/tasks/", json=task_data, headers=headers_a)

    response = await client.get("/tasks/stats", headers=headers_b)
    assert response.json()["por_status"] == {"nao iniciado": 0, "em andamento": 0, "finalizado": 0}

# Tarefa na lixeira não entra nas contas.
@pytest.mark.asyncio
async def test_stats_nao_conta_tarefas_apagadas(client, headers_a, drop_tasks):
    task_data = {"titulo": "Tarefa", "descricao": "Descrição", "data_inicio": AMANHA, "data_termino": DEPOIS, "nivel_prioridade": "alta"}
    response = await client.post("/tasks/", json=task_data, headers=headers_a)
    task_id = response.json()["id"]
    await client.post("/tasks/", json=task_data, headers=headers_a)

    await client.delete(f"/tasks/{task_id}", headers=headers_a)

    response = await client.get("/tasks/stats", headers=headers_a)
    assert response.json()["por_status"] == {"nao iniciado": 1, "em andamento": 0, "finalizado": 0}

# Contagem por prioridade e total.
@pytest.mark.asyncio
async def test_stats_conta_por_prioridade_e_total(client, headers_a, drop_tasks):
    task_data = {"titulo": "Tarefa", "descricao": "Descrição", "data_inicio": AMANHA, "data_termino": DEPOIS, "nivel_prioridade": "alta"}
    await client.post("/tasks/", json=task_data, headers=headers_a)
    await client.post("/tasks/", json=task_data, headers=headers_a)
    task_data["nivel_prioridade"] = "baixa"
    await client.post("/tasks/", json=task_data, headers=headers_a)

    response = await client.get("/tasks/stats", headers=headers_a)
    assert response.json()["por_prioridade"] == {"baixa": 1, "media": 0, "alta": 2}
    assert response.json()["total"] == 3

# Atrasadas: mesmo truque do filtro de atrasadas, mudando as datas direto no banco.
@pytest.mark.asyncio
async def test_stats_conta_atrasadas(client, headers_a, drop_tasks):
    task_data = {"titulo": "Tarefa", "descricao": "Descrição", "data_inicio": AMANHA, "data_termino": DEPOIS, "nivel_prioridade": "alta"}
    response = await client.post("/tasks/", json=task_data, headers=headers_a)
    task_id = response.json()["id"]
    await client.post("/tasks/", json=task_data, headers=headers_a)

    passado = datetime.now(timezone.utc) - timedelta(days=3)
    await db._db[Task._collection].update_one(
        {"_id": ObjectId(task_id)},
        {"$set": {"data_inicio": passado, "data_termino": passado}},
    )

    response = await client.get("/tasks/stats", headers=headers_a)
    assert response.json()["atrasadas"] == 1

# --- Recorrência ---
# Tarefa recorrente (diaria, semanal, mensal) ganha a próxima ocorrência ao ser finalizada.
# Criar com recorrência válida: 201.
@pytest.mark.asyncio
async def test_criar_tarefa_com_recorrencia(client, headers_a, drop_tasks):
    task_data = {"titulo": "Pagar conta de luz", "descricao": "Conta mensal", "data_inicio": AMANHA, "data_termino": DEPOIS, "nivel_prioridade": "media", "recorrencia": "semanal"}
    response = await client.post("/tasks/", json=task_data, headers=headers_a)
    assert response.status_code == 201
    assert response.json()["recorrencia"] == "semanal"

# Valor fora da lista ("anual") é recusado: 422.
@pytest.mark.asyncio
async def test_recorrencia_invalida_retorna_422(client, headers_a, drop_tasks):
    task_data = {"titulo": "Pagar conta de luz", "descricao": "Conta mensal", "data_inicio": AMANHA, "data_termino": DEPOIS, "nivel_prioridade": "media", "recorrencia": "anual"}
    response = await client.post("/tasks/", json=task_data, headers=headers_a)
    assert response.status_code == 422

# Auxiliar: finaliza uma tarefa passando antes por "em andamento" (pular etapa daria 409).
# Devolve a resposta da finalização, que traz o proxima_ocorrencia_id.
async def finalizar_tarefa(client, task_id, headers):
    await client.patch(f"/tasks/{task_id}/status", params={"status": "em andamento"}, headers=headers)
    return await client.patch(f"/tasks/{task_id}/status", params={"status": "finalizado"}, headers=headers)


# Finalizar uma tarefa semanal cria a próxima: começa "nao iniciado", continua semanal e termina 7 dias depois.
# Detalhe: o Mongo guarda datas só até os milissegundos, então o DEPOIS daqui (com microssegundos) não volta
# do banco exatamente igual. Por isso a comparação usa duas datas que vieram da API (a da original e a da
# próxima), e não o DEPOIS deste arquivo.
@pytest.mark.asyncio
async def test_finalizar_tarefa_recorrente_gera_a_proxima(client, headers_a, drop_tasks):
    task_data = {"titulo": "Reunião de equipe", "descricao": "Semanal", "data_inicio": AMANHA, "data_termino": DEPOIS, "nivel_prioridade": "media", "recorrencia": "semanal"}
    original = (await client.post("/tasks/", json=task_data, headers=headers_a)).json()

    response = await finalizar_tarefa(client, original["id"], headers_a)
    proxima_id = response.json()["proxima_ocorrencia_id"]
    assert proxima_id is not None

    proxima = (await client.get(f"/tasks/{proxima_id}", headers=headers_a)).json()
    assert proxima["status"] == "nao iniciado"
    assert proxima["recorrencia"] == "semanal"
    termino_original = datetime.fromisoformat(response.json()["data_termino"])
    assert datetime.fromisoformat(proxima["data_termino"]) == termino_original + timedelta(days=7)


# Tarefa sem recorrência não gera nada: proxima_ocorrencia_id é None e a lista continua com 1.
@pytest.mark.asyncio
async def test_finalizar_tarefa_comum_nao_gera_proxima(client, headers_a, drop_tasks):
    task_data = {"titulo": "Tarefa comum", "descricao": "Sem recorrência", "data_inicio": AMANHA, "data_termino": DEPOIS, "nivel_prioridade": "media"}
    original = (await client.post("/tasks/", json=task_data, headers=headers_a)).json()

    response = await finalizar_tarefa(client, original["id"], headers_a)
    assert response.json()["proxima_ocorrencia_id"] is None

    tarefas = (await client.get("/tasks/", headers=headers_a)).json()["docs"]
    assert len(tarefas) == 1


# Finalizar, reabrir e finalizar de novo não pode criar uma segunda cópia: continuam só 2 tarefas
# (a original e a próxima).
@pytest.mark.asyncio
async def test_finalizar_de_novo_nao_duplica_a_proxima(client, headers_a, drop_tasks):
    task_data = {"titulo": "Reunião de equipe", "descricao": "Semanal", "data_inicio": AMANHA, "data_termino": DEPOIS, "nivel_prioridade": "media", "recorrencia": "semanal"}
    original = (await client.post("/tasks/", json=task_data, headers=headers_a)).json()

    await finalizar_tarefa(client, original["id"], headers_a)
    await finalizar_tarefa(client, original["id"], headers_a)

    tarefas = (await client.get("/tasks/", headers=headers_a)).json()["docs"]
    assert len(tarefas) == 2

# --- Compartilhamento ---
# A dona pode compartilhar a tarefa com outra pessoa (pelo e-mail), com permissão "leitura" ou "edicao".
# Estes e-mails são os mesmos que headers_a e headers_b cadastram no conftest.
EMAIL_A = "teste@example.com"
EMAIL_B = "teste2@example.com"


# Auxiliares para não repetir o mesmo código em todos os testes de compartilhamento.
# criar_tarefa devolve o JSON da tarefa criada (com id e owner_id).
async def criar_tarefa(client, headers):
    task_data = {"titulo": "Planejar viagem", "descricao": "Roteiro de férias", "data_inicio": AMANHA, "data_termino": DEPOIS, "nivel_prioridade": "media"}
    return (await client.post("/tasks/", json=task_data, headers=headers)).json()


async def compartilhar(client, task_id, headers, email, permissao):
    return await client.post(f"/tasks/{task_id}/compartilhamentos", json={"email": email, "permissao": permissao}, headers=headers)


# Compartilhar dá 200, e a lista de compartilhamentos passa a ter B com "leitura".
@pytest.mark.asyncio
async def test_dono_compartilha_tarefa(client, headers_a, headers_b, drop_tasks):
    tarefa = await criar_tarefa(client, headers_a)

    response = await compartilhar(client, tarefa["id"], headers_a, EMAIL_B, "leitura")
    assert response.status_code == 200
    compartilhamentos = response.json()["compartilhamentos"]
    assert len(compartilhamentos) == 1
    assert compartilhamentos[0]["permissao"] == "leitura"


# Compartilhar de novo com a mesma pessoa atualiza a permissão em vez de criar outra entrada.
@pytest.mark.asyncio
async def test_compartilhar_de_novo_atualiza_sem_duplicar(client, headers_a, headers_b, drop_tasks):
    tarefa = await criar_tarefa(client, headers_a)
    await compartilhar(client, tarefa["id"], headers_a, EMAIL_B, "leitura")

    response = await compartilhar(client, tarefa["id"], headers_a, EMAIL_B, "edicao")
    compartilhamentos = response.json()["compartilhamentos"]
    assert len(compartilhamentos) == 1
    assert compartilhamentos[0]["permissao"] == "edicao"


# Compartilhar consigo mesma: 400.
@pytest.mark.asyncio
async def test_compartilhar_consigo_mesma_retorna_400(client, headers_a, drop_tasks):
    tarefa = await criar_tarefa(client, headers_a)

    response = await compartilhar(client, tarefa["id"], headers_a, EMAIL_A, "leitura")
    assert response.status_code == 400


# E-mail sem conta: 404.
@pytest.mark.asyncio
async def test_compartilhar_com_email_inexistente_retorna_404(client, headers_a, drop_tasks):
    tarefa = await criar_tarefa(client, headers_a)

    response = await compartilhar(client, tarefa["id"], headers_a, "ninguem@example.com", "leitura")
    assert response.status_code == 404


# Os dois testes abaixo fazem o MESMO pedido (B tentando compartilhar a tarefa de A), mudando só o acesso de B:
# - B tem "edicao": B já sabe que a tarefa existe, mas só a dona compartilha, então 403 (sem permissão).
# - B não tem acesso nenhum: 404, para não revelar que a tarefa existe.
# Juntos, eles protegem a ordem das checagens em buscar_tarefa_com_acesso: primeiro "ela existe para você?"
# (404), depois "você pode fazer isso?" (403).
@pytest.mark.asyncio
async def test_quem_edita_nao_pode_compartilhar(client, headers_a, headers_b, drop_tasks):
    tarefa = await criar_tarefa(client, headers_a)
    await compartilhar(client, tarefa["id"], headers_a, EMAIL_B, "edicao")

    response = await compartilhar(client, tarefa["id"], headers_b, EMAIL_A, "leitura")
    assert response.status_code == 403


@pytest.mark.asyncio
async def test_estranho_nao_pode_compartilhar(client, headers_a, headers_b, drop_tasks):
    tarefa = await criar_tarefa(client, headers_a)

    response = await compartilhar(client, tarefa["id"], headers_b, EMAIL_A, "leitura")
    assert response.status_code == 404


# Descompartilhar: 204, e a lista volta a ficar vazia. O id de B vem da resposta do compartilhamento.
@pytest.mark.asyncio
async def test_dono_descompartilha_tarefa(client, headers_a, headers_b, drop_tasks):
    tarefa = await criar_tarefa(client, headers_a)
    response = await compartilhar(client, tarefa["id"], headers_a, EMAIL_B, "leitura")
    id_b = response.json()["compartilhamentos"][0]["user_id"]

    response = await client.delete(f"/tasks/{tarefa['id']}/compartilhamentos/{id_b}", headers=headers_a)
    assert response.status_code == 204

    tarefa_depois = (await client.get(f"/tasks/{tarefa['id']}", headers=headers_a)).json()
    assert tarefa_depois["compartilhamentos"] == []


# A dona não pode ser "removida" da própria tarefa: 400.
@pytest.mark.asyncio
async def test_nao_pode_remover_a_dona(client, headers_a, drop_tasks):
    tarefa = await criar_tarefa(client, headers_a)

    response = await client.delete(f"/tasks/{tarefa['id']}/compartilhamentos/{tarefa['owner_id']}", headers=headers_a)
    assert response.status_code == 400

# --- O que cada permissão pode fazer ---
# leitura: só ver. edicao: ver, editar e mudar status. Apagar: só a dona.
# Leitura pode ver a tarefa.
@pytest.mark.asyncio
async def test_leitura_pode_ver_a_tarefa(client, headers_a, headers_b, drop_tasks):
    tarefa = await criar_tarefa(client, headers_a)
    await compartilhar(client, tarefa["id"], headers_a, EMAIL_B, "leitura")

    response = await client.get(f"/tasks/{tarefa['id']}", headers=headers_b)
    assert response.status_code == 200
    assert response.json()["titulo"] == "Planejar viagem"


# Leitura não pode editar: 403 (ela já vê a tarefa, então esconder com 404 não faria sentido).
@pytest.mark.asyncio
async def test_leitura_nao_pode_editar(client, headers_a, headers_b, drop_tasks):
    tarefa = await criar_tarefa(client, headers_a)
    await compartilhar(client, tarefa["id"], headers_a, EMAIL_B, "leitura")

    response = await client.patch(f"/tasks/{tarefa['id']}", json={"titulo": "Novo"}, headers=headers_b)
    assert response.status_code == 403


# Leitura também não pode adicionar subtarefa.
@pytest.mark.asyncio
async def test_leitura_nao_pode_adicionar_subtarefa(client, headers_a, headers_b, drop_tasks):
    tarefa = await criar_tarefa(client, headers_a)
    await compartilhar(client, tarefa["id"], headers_a, EMAIL_B, "leitura")

    response = await client.post(f"/tasks/{tarefa['id']}/subtasks", json={"titulo": "Passo 1"}, headers=headers_b)
    assert response.status_code == 403


# Edição pode editar.
@pytest.mark.asyncio
async def test_edicao_pode_editar(client, headers_a, headers_b, drop_tasks):
    tarefa = await criar_tarefa(client, headers_a)
    await compartilhar(client, tarefa["id"], headers_a, EMAIL_B, "edicao")

    response = await client.patch(f"/tasks/{tarefa['id']}", json={"titulo": "Novo"}, headers=headers_b)
    assert response.status_code == 200
    assert response.json()["titulo"] == "Novo"


# Edição pode mudar o status.
@pytest.mark.asyncio
async def test_edicao_pode_mudar_status(client, headers_a, headers_b, drop_tasks):
    tarefa = await criar_tarefa(client, headers_a)
    await compartilhar(client, tarefa["id"], headers_a, EMAIL_B, "edicao")

    response = await client.patch(f"/tasks/{tarefa['id']}/status", params={"status": "em andamento"}, headers=headers_b)
    assert response.status_code == 200


# Mas edição não pode apagar: isso é só da dona (403).
@pytest.mark.asyncio
async def test_edicao_nao_pode_apagar(client, headers_a, headers_b, drop_tasks):
    tarefa = await criar_tarefa(client, headers_a)
    await compartilhar(client, tarefa["id"], headers_a, EMAIL_B, "edicao")

    response = await client.delete(f"/tasks/{tarefa['id']}", headers=headers_b)
    assert response.status_code == 403


# Depois de descompartilhada, B perde o acesso e volta a receber 404.
@pytest.mark.asyncio
async def test_descompartilhada_perde_o_acesso(client, headers_a, headers_b, drop_tasks):
    tarefa = await criar_tarefa(client, headers_a)
    response = await compartilhar(client, tarefa["id"], headers_a, EMAIL_B, "leitura")
    id_b = response.json()["compartilhamentos"][0]["user_id"]

    await client.delete(f"/tasks/{tarefa['id']}/compartilhamentos/{id_b}", headers=headers_a)

    response = await client.get(f"/tasks/{tarefa['id']}", headers=headers_b)
    assert response.status_code == 404

# --- Lista de compartilhadas (GET /tasks/compartilhadas) ---
# Tarefas compartilhadas comigo ficam numa lista separada das minhas.
# A convidada vê a tarefa na lista de compartilhadas.
@pytest.mark.asyncio
async def test_compartilhada_aparece_para_a_convidada(client, headers_a, headers_b, drop_tasks):
    tarefa = await criar_tarefa(client, headers_a)
    await compartilhar(client, tarefa["id"], headers_a, EMAIL_B, "leitura")

    response = await client.get("/tasks/compartilhadas", headers=headers_b)
    assert response.status_code == 200
    docs = response.json()["docs"]
    assert len(docs) == 1
    assert docs[0]["id"] == tarefa["id"]


# A dona não vê a própria tarefa ali (ela já aparece na lista principal dela).
@pytest.mark.asyncio
async def test_dona_nao_ve_a_propria_tarefa_nas_compartilhadas(client, headers_a, headers_b, drop_tasks):
    tarefa = await criar_tarefa(client, headers_a)
    await compartilhar(client, tarefa["id"], headers_a, EMAIL_B, "leitura")

    response = await client.get("/tasks/compartilhadas", headers=headers_a)
    assert response.json()["docs"] == []


# E a tarefa compartilhada não se mistura na lista principal da convidada.
@pytest.mark.asyncio
async def test_compartilhada_nao_aparece_na_lista_principal_da_convidada(client, headers_a, headers_b, drop_tasks):
    tarefa = await criar_tarefa(client, headers_a)
    await compartilhar(client, tarefa["id"], headers_a, EMAIL_B, "leitura")

    response = await client.get("/tasks/", headers=headers_b)
    assert response.json()["docs"] == []


# Tarefa apagada pela dona some também da lista de compartilhadas.
@pytest.mark.asyncio
async def test_tarefa_apagada_some_das_compartilhadas(client, headers_a, headers_b, drop_tasks):
    tarefa = await criar_tarefa(client, headers_a)
    await compartilhar(client, tarefa["id"], headers_a, EMAIL_B, "leitura")

    await client.delete(f"/tasks/{tarefa['id']}", headers=headers_a)

    response = await client.get("/tasks/compartilhadas", headers=headers_b)
    assert response.json()["docs"] == []

@pytest.mark.asyncio
async def test_editar_com_id_invalido_retorna_422(client, headers_a, drop_tasks):
    response = await client.patch("/tasks/abc", json={"titulo": "Novo"}, headers=headers_a)
    assert response.status_code == 422

import pytest

@pytest.mark.asyncio
async def test_listar_tarefas_sem_token_retorna_401(client, drop_users):
    response = await client.get("/tasks/")
    assert response.status_code == 401

@pytest.mark.asyncio
async def test_dono_ve_tarefas(client, headers_a, drop_users, drop_tasks):
    # Cria uma tarefa para o usuário A
    task_data = {"titulo": "Tarefa do Usuário A", "descricao": "Descrição da tarefa A", "status": "nao iniciado", "data_inicio": "2024-01-01", "data_termino": "2024-01-02", "nivel_prioridade": "alta"}
    response = await client.post("/tasks/", json=task_data, headers=headers_a)
    assert response.status_code == 201

    # Lista as tarefas do usuário A
    response = await client.get("/tasks/", headers=headers_a)
    assert response.status_code == 200
    tasks = response.json()
    assert len(tasks) == 1
    assert tasks[0]["titulo"] == "Tarefa do Usuário A"

@pytest.mark.asyncio
async def test_outro_usuario_nao_ve_tarefas(client, headers_a, headers_b, drop_users, drop_tasks):
    # Cria uma tarefa para o usuário A
    task_data = {"titulo": "Tarefa do Usuário A", "descricao": "Descrição da tarefa A", "status": "nao iniciado", "data_inicio": "2024-01-01", "data_termino": "2024-01-02", "nivel_prioridade": "alta"}
    response = await client.post("/tasks/", json=task_data, headers=headers_a)
    assert response.status_code == 201

    # Lista as tarefas do usuário B (que não criou nenhuma tarefa)
    response = await client.get("/tasks/", headers=headers_b)
    assert response.status_code == 200
    tasks = response.json()
    assert len(tasks) == 0  # Usuário B não deve ver tarefas do usuário A   

@pytest.mark.asyncio
async def test_outro_usuario_nao_acessa_tarefa_pelo_id(client, headers_a, headers_b, drop_users, drop_tasks):
    # Cria uma tarefa para o usuário A
    task_data = {"titulo": "Tarefa do Usuário A", "descricao": "Descrição da tarefa A", "status": "nao iniciado", "data_inicio": "2024-01-01", "data_termino": "2024-01-02", "nivel_prioridade": "alta"}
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

@pytest.mark.asyncio
async def test_transicao_valida_retorna_200(client, headers_a, drop_tasks):
    task_data = {"titulo": "Tarefa", "descricao": "Descrição", "status": "nao iniciado", "data_inicio": "2024-01-01", "data_termino": "2024-01-02", "nivel_prioridade": "alta"}
    response = await client.post("/tasks/", json=task_data, headers=headers_a)
    task_id = response.json()["id"]

    response = await client.patch(f"/tasks/{task_id}/status", params={"status": "em andamento"}, headers=headers_a)
    assert response.status_code == 200
    assert response.json()["status"] == "em andamento"

@pytest.mark.asyncio
async def test_transicao_invalida_retorna_409(client, headers_a, drop_tasks):
    task_data = {"titulo": "Tarefa", "descricao": "Descrição", "status": "finalizado", "data_inicio": "2024-01-01", "data_termino": "2024-01-02", "nivel_prioridade": "alta"}
    response = await client.post("/tasks/", json=task_data, headers=headers_a)
    task_id = response.json()["id"]
    
    response = await client.patch(f"/tasks/{task_id}/status", params={"status": "nao iniciado"}, headers=headers_a)
    assert response.status_code == 409

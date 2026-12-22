from fastapi import APIRouter, status, Depends, Query
from app.modules.tasks.actions.create_task import create_task
from app.modules.tasks.actions.get_tasks import get_tasks
from app.modules.tasks.actions.get_task import get_task
from app.modules.tasks.actions.task_edit import task_edit
from app.modules.tasks.actions.task_delete import task_delete
from app.modules.tasks.actions.task_update import task_update
from app.modules.tasks.actions.subtask_create import subtask_create
from app.modules.tasks.actions.subtask_update import subtask_update
from app.modules.tasks.actions.subtask_delete import subtask_delete
from app.modules.tasks.actions.task_restore import task_restore
from app.modules.tasks.actions.get_stats import get_stats
from app.modules.tasks.models.task import TaskStatus, CriarTarefa, EditarTarefa, CriarSubtarefa, EditarSubtarefa, TaskPriority, TaskOrdenacao, TaskOrdem, CompartilharTarefa
from app.modules.tasks.actions.task_share import task_share
from app.modules.tasks.actions.task_unshare import task_unshare
from app.modules.tasks.actions.get_shared_tasks import get_shared_tasks
from pyodmongo import Id
from app.modules.users.services.auth import get_current_user

# Rotas do módulo de tarefas. O router só "traduz" HTTP: lê parâmetros, pega o usuário logado
# e chama a action. Toda regra de negócio e os erros (HTTPException) ficam nas actions.
# Depends(get_current_user) em todas as rotas: sem token válido não se chega à action,
# e a action sempre recebe quem está logado (é daí que vem o dono/permissão).
router = APIRouter()

@router.post("/", name="Criar Tarefa", status_code=status.HTTP_201_CREATED)
async def create_task_router(dados: CriarTarefa, user = Depends(get_current_user)):
    return await create_task(task=dados, user=user)

# Parâmetros que não estão no caminho viram query string.
# Os tipos Literal (TaskStatus, TaskOrdenacao...) fazem o FastAPI recusar valores inválidos com 422.
# Query(ge=1, le=100) limita a paginação: no máximo 100 por página, para ninguém pedir a coleção inteira.
@router.get("/", name="Listar Tarefas", status_code=status.HTTP_200_OK) 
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
    return await get_tasks(user=user, status=status,atrasadas=atrasadas,busca=busca, prioridade=prioridade,ordenar=ordenar, ordem=ordem, tag=tag, pagina=pagina, por_pagina=por_pagina )

# ATENÇÃO À ORDEM: /stats e /compartilhadas precisam vir ANTES de /{id}.
# O FastAPI testa as rotas na ordem em que foram declaradas; se /{id} viesse primeiro,
# "stats" seria tratado como se fosse o id de uma tarefa.
@router.get("/stats", name="Estatísticas", status_code=status.HTTP_200_OK)
async def stats_router(user = Depends(get_current_user)):
    return await get_stats(user=user)

@router.get("/compartilhadas", name="Tarefas compartilhadas comigo", status_code=status.HTTP_200_OK)
async def shared_tasks_router(
    user = Depends(get_current_user),
    pagina: int = Query(default=1, ge=1),
    por_pagina: int = Query(default=10, ge=1, le=100),
):
    return await get_shared_tasks(user=user, pagina=pagina, por_pagina=por_pagina)

# id: Id (tipo do pyodmongo) valida o formato de ObjectId antes de chegar na action.
@router.get("/{id}", name="Mostrar Tarefa", status_code=status.HTTP_200_OK)
async def show_one_task_router(id: Id, user = Depends(get_current_user)):
    return await get_task(id = id, user=user)

# Status tem rota própria (separada do PATCH /{id}) porque segue regras extras: tabela de transições,
# subtarefas concluídas, concluida_em e criação da próxima ocorrência das recorrentes.
@router.patch("/{id}/status", name="Mudar status", status_code=status.HTTP_200_OK)
async def edit_task_router(id: Id, status: TaskStatus, user = Depends(get_current_user)):
    return await task_edit(id=id, status=status, user=user)

# 204 = deu certo e não há corpo na resposta (a action não devolve nada).
@router.delete("/{id}", name="Excluir Tarefa", status_code=status.HTTP_204_NO_CONTENT)
async def delete_task_router(id: Id, user = Depends(get_current_user)):
    return await task_delete(id=id, user=user)

@router.patch("/{id}", name="Editar tarefa",status_code=status.HTTP_200_OK)
async def update_task_router(id: Id, dados: EditarTarefa, user=Depends(get_current_user)):
    return await task_update(id=id, dados=dados, user=user)

@router.post("/{id}/subtasks", name="Adicionar Subtarefa",status_code=status.HTTP_201_CREATED)
async def create_subtask_router(id: Id, dados: CriarSubtarefa, user = Depends(get_current_user)):
    return await subtask_create(id=id, dados=dados, user=user)

@router.patch("/{id}/subtasks/{sub_id}", name="Editar Subtarefa", status_code=status.HTTP_200_OK)
async def updade_subtask_router(id: Id, sub_id: str, dados: EditarSubtarefa, user=Depends(get_current_user)):
    return await subtask_update(id=id, sub_id=sub_id, dados=dados, user=user)

@router.delete("/{id}/subtasks/{sub_id}", name="Excluir Subtarefa", status_code=status.HTTP_204_NO_CONTENT)
async def delete_subtask_router(id: Id, sub_id: str, user = Depends(get_current_user)):
    return await subtask_delete(id=id , sub_id=sub_id, user=user)

# POST (e não PATCH) porque é uma "ação" sobre a tarefa (desfazer a exclusão), não a edição de um campo.
@router.post("/{id}/restore", name="Restaurar Tarefa", status_code=status.HTTP_200_OK)
async def restore_task_router(id: Id, user = Depends(get_current_user)):
    return await task_restore(id=id, user=user)

# 200 (e não 201) porque compartilhar de novo com a mesma pessoa só atualiza a permissão (upsert):
# nem sempre algo novo é criado.
@router.post("/{id}/compartilhamentos", name="Compartilhar Tarefa", status_code=status.HTTP_200_OK)
async def share_task_router(id: Id, dados: CompartilharTarefa, user = Depends(get_current_user)):
    return await task_share(id=id, dados=dados, user=user)

# Aqui a convidada é identificada pelo user_id (o que fica salvo na lista), e não pelo e-mail.
@router.delete("/{id}/compartilhamentos/{user_id}", name="Descompartilhar Tarefa", status_code=status.HTTP_204_NO_CONTENT)
async def unshare_task_router(id: Id, user_id: str, user = Depends(get_current_user)):
    await task_unshare(id=id, user_id=user_id, user=user)


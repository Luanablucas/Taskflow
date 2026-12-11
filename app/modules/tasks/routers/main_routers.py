from fastapi import APIRouter, status, Depends
from app.modules.tasks.actions.create_task import create_task
from app.modules.tasks.actions.get_tasks import get_tasks
from app.modules.tasks.actions.get_task import get_task
from app.modules.tasks.actions.task_edit import task_edit
from app.modules.tasks.actions.task_delete import task_delete
from app.modules.tasks.models.task import TaskStatus, CriarTarefa
from pyodmongo import Id
from app.modules.users.services.auth import get_current_user

router = APIRouter()

@router.post("/", name="Criar Tarefa", status_code=status.HTTP_201_CREATED)
async def create_task_router(dados: CriarTarefa, user = Depends(get_current_user)):
    return await create_task(task=dados, user=user)

@router.get("/", name="Listar Tarefas", status_code=status.HTTP_200_OK) 
async def show_task_router(user = Depends(get_current_user)):
    return await get_tasks(user=user)

@router.get("/{id}", name="Mostrar Tarefa", status_code=status.HTTP_200_OK)
async def show_one_task_router(id: Id, user = Depends(get_current_user)):
    return await get_task(id = id, user=user)

@router.patch("/{id}/status", name="Mudar status", status_code=status.HTTP_200_OK)
async def edit_task_router(id: Id, status: TaskStatus, user = Depends(get_current_user)):
    return await task_edit(id=id, status=status, user=user)

@router.delete("/{id}", name="Excluir Tarefa", status_code=status.HTTP_204_NO_CONTENT)
async def delete_task_router(id: Id, user = Depends(get_current_user)):
    return await task_delete(id=id, user=user)
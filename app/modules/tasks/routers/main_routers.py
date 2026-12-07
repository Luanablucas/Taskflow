from fastapi import APIRouter, status, Depends
from app.modules.tasks.actions.create_task import create_task
from app.modules.tasks.actions.get_tasks import get_tasks
from app.modules.tasks.actions.get_task import get_task
from app.modules.tasks.actions.task_edit import task_edit
from app.modules.tasks.actions.task_delete import task_delete
from typing import Literal
from app.modules.tasks.models.task import CriarTarefa
from pyodmongo import Id

router = APIRouter()

@router.post("/", name="Criar Tarefa", status_code=status.HTTP_201_CREATED)
async def create_task_router(dados: CriarTarefa): 
    return await create_task(task=dados)

@router.get("/", name="Listar Tarefas", status_code=status.HTTP_200_OK) 
async def show_task_router():
    return await get_tasks()

@router.get("/{id}", name="Mostrar Tarefa", status_code=status.HTTP_200_OK)
async def show_one_task_router(id: Id):
    return await get_task(id = id)

@router.put("/{id}", name="Editar Tarefa", status_code=status.HTTP_200_OK)
async def edit_task_router(id: Id, status: Literal["nao   iniciado", "em andamento", "finalizado"]):
    return await task_edit(id=id, status=status)

@router.delete("/{id}", name="Excluir Tarefa", status_code=status.HTTP_204_NO_CONTENT)
async def delete_task_router(id: Id):
    return await task_delete(id=id)
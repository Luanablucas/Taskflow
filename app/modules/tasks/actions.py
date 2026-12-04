from app.core.database import db
from .models import Task, CriarTarefa
from fastapi import HTTPException
from typing import Literal

async def create_task(task: CriarTarefa): #criar tarefa
    tarefa = Task(**task.model_dump()) #converte o schema de entrada no modelo do banco
    await db.save(tarefa)
    return tarefa

async def get_tasks():  #Sem query, o PyODMongo busca todos os documentos da coleção task.
    tarefas = await db.find_many(Model=Task) #exibir tarefa
    return tarefas

async def get_task(id: str): #exibir uma única tarefa baseada no ID
    tarefas = await db.find_one(Model=Task, query=Task.id == id)
    if tarefas is None: 
        raise HTTPException(status_code=404, detail="Task not found")
    return tarefas

async def task_edit(status: Literal["nao iniciado", "em andamento", "finalizado"], id: str): #editar o status de uma tarefa puxando o id dela
    tarefa: Task = await db.find_one(Model=Task, query=Task.id == id)
    if tarefa is None: 
        raise HTTPException(status_code=404, detail="Task not found or New status not found") 
    tarefa.status = status
    print(tarefa.status)
    await db.save(tarefa)
    return tarefa
    
async def task_delete(id: str): #excluir uma tarefa
    tarefa = await db.find_one(Model=Task, query=Task.id == id)
    if tarefa is None: 
        raise HTTPException(status_code=404, detail="Task not found")
    await db.delete(Model=Task, query=Task.id == id)






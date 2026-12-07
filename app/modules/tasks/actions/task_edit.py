from app.core.database import db
from app.modules.tasks.models.task import Task
from fastapi import HTTPException
from typing import Literal

async def task_edit(status: Literal["nao iniciado", "em andamento", "finalizado"], id: str): #editar o status de uma tarefa puxando o id dela
    tarefa: Task = await db.find_one(Model=Task, query=Task.id == id)
    if tarefa is None: 
        raise HTTPException(status_code=404, detail="Task not found or New status not found") 
    tarefa.status = status
    print(tarefa.status)
    await db.save(tarefa)
    return tarefa

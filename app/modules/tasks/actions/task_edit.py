from app.core.database import db
from app.modules.tasks.models.task import Task, TaskStatus
from fastapi import HTTPException
from app.modules.users.models.user_db import User
from pyodmongo.queries import and_
from app.modules.tasks.services.rules import pode_mudar, pode_finalizar
from datetime import datetime, timezone

async def task_edit(status: TaskStatus, id: str, user: User): #editar o status de uma tarefa puxando o id dela
    tarefa: Task = await db.find_one(Model=Task, query=and_(Task.id == id, Task.owner_id == str(user.id)))
    if tarefa is None: 
        raise HTTPException(status_code=404, detail="Task not found") 
    if not pode_mudar(tarefa.status, status):
        raise HTTPException(status_code=409, detail=f"Não é possível mudar de {tarefa.status} para {status}")
    if status == "finalizado" and not pode_finalizar(tarefa.subtarefas):
        raise HTTPException(status_code=409, detail="A tarefa tem subtarefas abertas")
    if status == "finalizado":
        tarefa.concluida_em = datetime.now(timezone.utc)
    else:
        tarefa.concluida_em = None
    tarefa.status = status
    await db.save(tarefa)
    return tarefa

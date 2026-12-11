from app.core.database import db
from app.modules.tasks.models.task import Task, CriarSubtarefa, Subtarefa
from fastapi import HTTPException
from app.modules.users.models.user_db import User
from pyodmongo.queries import and_

async def subtask_create(id: str, dados: CriarSubtarefa, user: User):
    tarefa = await db.find_one(Model=Task, query=and_(Task.id == id, Task.owner_id == str(user.id)))
    if tarefa is None:
        raise HTTPException(status_code=404, detail="Tarefa não encontrada")
    if len(tarefa.subtarefas) >= 20:
        raise HTTPException(status_code=409, detail="Limite de 20 subtarefas")
    tarefa.subtarefas.append(Subtarefa(titulo=dados.titulo))
    await db.save(tarefa) 
    return tarefa
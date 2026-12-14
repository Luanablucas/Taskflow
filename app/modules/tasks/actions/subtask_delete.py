from app.core.database import db
from app.modules.tasks.models.task import Task
from fastapi import HTTPException
from app.modules.users.models.user_db import User
from pyodmongo.queries import and_

async def subtask_delete(id: str, sub_id: str, user: User):
    tarefa: Task = await db.find_one(Model=Task, query=and_(Task.id == id, Task.owner_id == str(user.id)))
    if tarefa is None: 
        raise HTTPException(status_code=404, detail="Tarefa não encontrada") 
    sub = next((s for s in tarefa.subtarefas if s.id == sub_id), None)
    if sub is None:
        raise HTTPException(status_code=404, detail="Subtarefa não encontrada")
    tarefa.subtarefas.remove(sub)
    await db.save(tarefa)
  
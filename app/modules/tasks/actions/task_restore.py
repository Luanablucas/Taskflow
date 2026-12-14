from app.core.database import db
from app.modules.tasks.models.task import Task
from app.modules.users.models.user_db import User
from fastapi import HTTPException
from pyodmongo.queries import and_

async def task_restore(id: str, user: User):
    tarefa = await db.find_one(
        Model=Task,
        query=and_(Task.id == id, Task.owner_id == str(user.id), Task.deletado_em != None,)
    )
    if tarefa is None:
        raise HTTPException(status_code=404, detail="Tarefa não encontrada")
    tarefa.deletado_em = None
    await db.save(tarefa)
    return tarefa
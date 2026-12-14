from app.core.database import db
from app.modules.tasks.models.task import Task
from app.modules.users.models.user_db import User
from pyodmongo.queries import and_
from fastapi import HTTPException

async def buscar_tarefa_do_dono(id: str, user: User) -> Task:
    tarefa = await db.find_one(
        Model=Task,
        query=and_(Task.id == id, Task.owner_id == str(user.id), Task.deletado_em == None), 
    )
    if tarefa is None:
        raise HTTPException(status_code=404, detail="Tarefa não encontrada")
    return tarefa
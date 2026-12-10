from app.core.database import db
from app.modules.tasks.models.task import Task
from fastapi import HTTPException
from app.modules.users.models.user_db import User
from pyodmongo.queries import and_

async def get_task(id: str, user: User): #exibir uma única tarefa baseada no ID
    tarefas = await db.find_one(Model=Task, query=and_(Task.id == id, Task.owner_id == str(user.id)))
    if tarefas is None: 
        raise HTTPException(status_code=404, detail="Task not found") 
    return tarefas

from app.core.database import db
from app.modules.tasks.models.task import Task
from fastapi import HTTPException
from app.modules.users.models.user_db import User
from pyodmongo.queries import and_

async def task_delete(id: str, user: User): #excluir uma tarefa
    tarefa = await db.find_one(Model=Task, query=and_(Task.id == id, Task.owner_id == str(user.id)))
    if tarefa is None: 
        raise HTTPException(status_code=404, detail="Task not found")
    await db.delete(Model=Task, query=Task.id == id)
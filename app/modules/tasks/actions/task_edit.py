from app.core.database import db
from app.modules.tasks.models.task import Task, TaskStatus
from fastapi import HTTPException
from app.modules.users.models.user_db import User
from pyodmongo.queries import and_

async def task_edit(status: TaskStatus, id: str, user: User): #editar o status de uma tarefa puxando o id dela
    tarefa: Task = await db.find_one(Model=Task, query=and_(Task.id == id, Task.owner_id == str(user.id)))
    if tarefa is None: 
        raise HTTPException(status_code=404, detail="Task not found or New status not found") 
    tarefa.status = status
    await db.save(tarefa)
    return tarefa

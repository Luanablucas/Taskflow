from app.core.database import db
from app.modules.tasks.models.task import Task
from fastapi import HTTPException

async def task_delete(id: str): #excluir uma tarefa
    tarefa = await db.find_one(Model=Task, query=Task.id == id)
    if tarefa is None: 
        raise HTTPException(status_code=404, detail="Task not found")
    await db.delete(Model=Task, query=Task.id == id)
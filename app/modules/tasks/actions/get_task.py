from app.core.database import db
from app.modules.tasks.models.task import Task
from fastapi import HTTPException


async def get_task(id: str): #exibir uma única tarefa baseada no ID
    tarefas = await db.find_one(Model=Task, query=Task.id == id)
    if tarefas is None: 
        raise HTTPException(status_code=404, detail="Task not found")
    # if tarefas.id 
    return tarefas

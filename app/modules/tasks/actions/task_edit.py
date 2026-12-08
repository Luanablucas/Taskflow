from app.core.database import db
from app.modules.tasks.models.task import Task, TaskStatus
from fastapi import HTTPException

async def task_edit(status: TaskStatus, id: str): #editar o status de uma tarefa puxando o id dela
    tarefa: Task = await db.find_one(Model=Task, query=Task.id == id)
    if tarefa is None: 
        raise HTTPException(status_code=404, detail="Task not found or New status not found") 
    tarefa.status = status
    await db.save(tarefa)
    return tarefa

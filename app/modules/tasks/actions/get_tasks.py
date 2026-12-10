from app.core.database import db
from app.modules.tasks.models.task import Task
from app.modules.users.models.user_db import User

async def get_tasks(user: User):  
    tarefas = await db.find_many(Model=Task, query=Task.owner_id == str(user.id)) #exibir tarefa
    return tarefas
from app.modules.tasks.models.task import Task
from app.modules.users.models.user_db import User
from app.core.database import db
from pyodmongo.queries import and_

async def get_tasks(user: User):  
    tarefas = await db.find_many(
        Model=Task,
        query=and_(Task.owner_id == str(user.id), 
        Task.deletado_em == None)
        )
    return tarefas
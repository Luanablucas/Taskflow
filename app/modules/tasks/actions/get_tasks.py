from app.modules.tasks.models.task import Task
from app.modules.users.models.user_db import User
from app.core.database import db
from pyodmongo.queries import and_
from app.utils.string import to_lower_case

async def get_tasks(user: User, status =None, prioridade=None, tag=None):  
    condicoes = [Task.owner_id == str(user.id), Task.deletado_em == None]
    if status:
        condicoes.append(Task.status == status)
    if  prioridade:
        condicoes.append(Task.nivel_prioridade == prioridade)
    if tag:
        tag = to_lower_case(tag)
        condicoes.append(Task.tags == tag)
    tarefas = await db.find_many(
        Model=Task,
        query=and_(*condicoes))
    return tarefas
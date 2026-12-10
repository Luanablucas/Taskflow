from app.core.database import db
from app.modules.tasks.models.task import Task, CriarTarefa
from app.modules.users.models.user_db import User


async def create_task(task: CriarTarefa, user: User): #criar tarefa
    tarefa = Task(**task.model_dump(), owner_id=str(user.id)) #converte o schema de entrada no modelo do banco
    await db.save(tarefa)
    return tarefa
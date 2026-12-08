from app.core.database import db
from app.modules.tasks.models.task import Task, CriarTarefa

async def create_task(task: CriarTarefa): #criar tarefa
    tarefa = Task(**task.model_dump()) #converte o schema de entrada no modelo do banco
    await db.save(tarefa)
    return tarefa
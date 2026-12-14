from datetime import datetime, timezone
from app.modules.users.models.user_db import User
from app.modules.tasks.services.find_tasks import buscar_tarefa_do_dono
from app.core.database import db

async def task_delete(id: str, user: User): #excluir uma tarefa
    tarefa = await buscar_tarefa_do_dono(id, user)
    tarefa.deletado_em = datetime.now(timezone.utc)
    await db.save(tarefa)
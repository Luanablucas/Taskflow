from app.core.database import db
from fastapi import HTTPException
from app.modules.users.models.user_db import User
from app.modules.tasks.services.find_tasks import buscar_tarefa_do_dono

async def subtask_delete(id: str, sub_id: str, user: User):
    tarefa = await buscar_tarefa_do_dono(id, user)
    sub = next((s for s in tarefa.subtarefas if s.id == sub_id), None)
    if sub is None:
        raise HTTPException(status_code=404, detail="Subtarefa não encontrada")
    tarefa.subtarefas.remove(sub)
    await db.save(tarefa)
  
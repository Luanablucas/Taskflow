from app.core.database import db
from app.modules.tasks.models.task import Task, CriarTarefa
from app.modules.users.models.user_db import User
from fastapi import HTTPException
from datetime import datetime, timezone


async def create_task(task: CriarTarefa, user: User): #criar tarefa
    tarefa = Task(**task.model_dump(), owner_id=str(user.id)) #converte o schema de entrada no modelo do banco
    if task.data_termino < datetime.now(timezone.utc):
        raise HTTPException(status_code=422, detail="A data de término não pode estar no passado")
    await db.save(tarefa)
    return tarefa
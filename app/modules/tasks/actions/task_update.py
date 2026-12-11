from app.core.database import db
from app.modules.tasks.models.task import Task, CriarTarefa, EditarTarefa
from app.modules.users.models.user_db import User
from fastapi import HTTPException
from datetime import datetime, timezone
from pyodmongo.queries import and_

async def task_update(id: str, dados: EditarTarefa, user: User):
    tarefa = await db.find_one(Model=Task, query=and_(Task.id == id, Task.owner_id == str(user.id)))
    if tarefa is None:
        raise HTTPException(status_code=404, detail="Task not found")
    if tarefa.status == "finalizado":
        raise HTTPException(status_code=409, detail="Tarefa finalizada não pode ser editada")
    mudancas = dados.model_dump(exclude_none=True)
    for campo, valor in mudancas.items():
        setattr(tarefa, campo, valor)
    if tarefa.data_inicio > tarefa.data_termino:
        raise HTTPException(status_code=422, detail="Data de inicio não pode ser maior que a de término")
    if "data_termino" in mudancas and tarefa.data_termino < datetime.now(timezone.utc):
        raise HTTPException(status_code=422, detail="Data de término não pode estar no passado")
    await db.save(tarefa)
    return tarefa
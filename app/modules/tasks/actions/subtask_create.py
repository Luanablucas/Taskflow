from app.core.database import db
from app.modules.tasks.models.task import CriarSubtarefa, Subtarefa
from fastapi import HTTPException
from app.modules.users.models.user_db import User
from app.modules.tasks.services.find_tasks import buscar_tarefa_com_acesso

async def subtask_create(id: str, dados: CriarSubtarefa, user: User):
    tarefa = await buscar_tarefa_com_acesso(id, user, "edicao")
    if len(tarefa.subtarefas) >= 20:
        raise HTTPException(status_code=409, detail="Limite de 20 subtarefas")
    tarefa.subtarefas.append(Subtarefa(titulo=dados.titulo))
    await db.save(tarefa) 
    return tarefa
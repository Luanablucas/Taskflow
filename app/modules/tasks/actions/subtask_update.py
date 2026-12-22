from app.core.database import db
from app.modules.tasks.models.task import EditarSubtarefa
from fastapi import HTTPException
from app.modules.users.models.user_db import User
from app.modules.tasks.services.find_tasks import buscar_tarefa_com_acesso

async def subtask_update(id: str, sub_id: str, dados: EditarSubtarefa, user: User):
    tarefa = await buscar_tarefa_com_acesso(id, user, "edicao")
    sub = next((s for s in tarefa.subtarefas if s.id == sub_id), None)
    if sub is None:
        raise HTTPException(status_code=404, detail="Subtarefa não encontrada")
    mudancas = dados.model_dump(exclude_none=True)
    for campo, valor in mudancas.items():
        setattr(sub, campo, valor)
    await db.save(tarefa)
    return tarefa


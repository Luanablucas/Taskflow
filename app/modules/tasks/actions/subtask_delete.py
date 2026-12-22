from app.core.database import db
from fastapi import HTTPException
from app.modules.users.models.user_db import User
from app.modules.tasks.services.find_tasks import buscar_tarefa_com_acesso

async def subtask_delete(id: str, sub_id: str, user: User):
    tarefa = await buscar_tarefa_com_acesso(id, user, "edicao")
    # next(...) devolve a primeira subtarefa com esse id, ou None se nenhuma bater (o segundo argumento).

    sub = next((s for s in tarefa.subtarefas if s.id == sub_id), None)
    if sub is None:
        raise HTTPException(status_code=404, detail="Subtarefa não encontrada")
    # Aqui a exclusão é de verdade (sai da lista), diferente da tarefa, que usa soft delete.
    tarefa.subtarefas.remove(sub)
    await db.save(tarefa) # sem return: a rota responde 204 (sem corpo)
  
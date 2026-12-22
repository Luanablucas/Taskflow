from app.core.database import db
from app.modules.tasks.models.task import Task
from app.modules.users.models.user_db import User
from fastapi import HTTPException
from pyodmongo.queries import and_

# Tira uma tarefa da "lixeira" (desfaz o soft delete).
# Aqui queremos achar uma tarefa que ESTÁ excluída.
async def task_restore(id: str, user: User):
    # Por isso a consulta é própria: id + dona (só a dona restaura; convidados não) + deletado_em preenchido.
    # Se a tarefa não existe, não é dela ou não está excluída, a resposta é a mesma: 404.
    tarefa = await db.find_one(
        Model=Task,
        query=and_(Task.id == id, Task.owner_id == str(user.id), Task.deletado_em != None,)
    )
    if tarefa is None:
        raise HTTPException(status_code=404, detail="Tarefa não encontrada")
    tarefa.deletado_em = None
    await db.save(tarefa)
    return tarefa
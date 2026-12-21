from app.core.database import db
from app.modules.tasks.models.task import Task
from app.modules.users.models.user_db import User
from pyodmongo.queries import and_
from fastapi import HTTPException
from app.modules.tasks.services.rules import nivel_de_acesso, tem_acesso

#Minimo: o acesso que a ação exige ("leitura", "edicao" ou "dono"). Cada action vai dizer do que precisa. Por exemplo, o get_task vai chamar com "leitura", e o task_delete com "dono".
async def buscar_tarefa_do_dono(id: str, user: User) -> Task:
    tarefa = await db.find_one(
        Model=Task,
        query=and_(Task.id == id, Task.owner_id == str(user.id), Task.deletado_em == None), 
    )
    if tarefa is None:
        raise HTTPException(status_code=404, detail="Tarefa não encontrada")
    return tarefa

async def buscar_tarefa_com_acesso(id: str, user: User, minimo: str) -> Task:
    tarefa = await db.find_one(
        Model=Task,
        query=and_(Task.id == id, Task.deletado_em == None),
    )
    if tarefa is None:
        raise HTTPException(status_code=404, detail="Tarefa não encontrada")

    acesso = nivel_de_acesso(tarefa.owner_id, tarefa.compartilhamentos, (str.user.id))
    if acesso is None:
        raise HTTPException(status_code=404, detail="Tarefa não encontrada")

    if not tem_acesso(acesso, minimo):
        raise HTTPException(status_code=403, detail="Você não tem permissão para essa ação")

    return tarefa


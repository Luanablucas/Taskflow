from app.core.database import db
from app.modules.tasks.models.task import CriarSubtarefa, Subtarefa
from fastapi import HTTPException
from app.modules.users.models.user_db import User
from app.modules.tasks.services.find_tasks import buscar_tarefa_com_acesso

async def subtask_create(id: str, dados: CriarSubtarefa, user: User):
    # Adicionar subtarefa é editar a tarefa, então exige pelo menos "edicao".
    tarefa = await buscar_tarefa_com_acesso(id, user, "edicao")
    # Limite de 20 porque as subtarefas ficam embutidas no documento da tarefa: sem limite, o documento
    # poderia crescer sem parar. 
    if len(tarefa.subtarefas) >= 20:
        raise HTTPException(status_code=409, detail="Limite de 20 subtarefas")
    tarefa.subtarefas.append(Subtarefa(titulo=dados.titulo))
    # Como a subtarefa mora dentro da tarefa, salvamos a tarefa inteira; não existe "salvar só a subtarefa".
    await db.save(tarefa) 
    return tarefa
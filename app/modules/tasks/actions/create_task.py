from app.core.database import db
from app.modules.tasks.models.task import Task, CriarTarefa
from app.modules.users.models.user_db import User
from fastapi import HTTPException
from datetime import datetime, timezone


# Cria uma tarefa nova para o usuário logado.
async def create_task(task: CriarTarefa, user: User): #criar tarefa
    # O owner_id vem do token (user), nunca do corpo da requisição: assim ninguém cria tarefa em nome de outra pessoa.
    # Padrão "nao iniciado".
    tarefa = Task(**task.model_dump(), owner_id=str(user.id)) #converte o schema de entrada no modelo do banco
    # "Prazo no passado" é checado aqui, e não no model, porque a Task é revalidada a cada leitura do banco
    # (uma tarefa válida hoje quebraria amanhã). Só faz sentido barrar isso no momento de criar.
    if task.data_termino < datetime.now(timezone.utc):
        raise HTTPException(status_code=422, detail="A data de término não pode estar no passado")
    await db.save(tarefa)
    return tarefa
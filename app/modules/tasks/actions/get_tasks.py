from app.modules.tasks.models.task import Task
from app.modules.users.models.user_db import User
from app.core.database import db
from pyodmongo.queries import and_, text, sort
from app.utils.string import to_lower_case
from datetime import datetime, timezone

async def get_tasks(user: User, status=None, busca=None, prioridade=None, pagina=1, por_pagina=10, atrasadas=None,tag=None, ordenar=None, ordem ="asc"):  
    condicoes = [Task.owner_id == str(user.id), Task.deletado_em == None]
    if status:
        condicoes.append(Task.status == status)
    if  prioridade:
        condicoes.append(Task.nivel_prioridade == prioridade)
    if tag:
        tag = to_lower_case(tag)
        condicoes.append(Task.tags == tag)
    if atrasadas:
        condicoes.append(Task.data_termino < datetime.now(timezone.utc))
        condicoes.append(Task.status != "finalizado")
    if busca:
        condicoes.append(text(busca))
    campos_ordenacao = {
        "data_termino": Task.data_termino,
        "data_inicio": Task.data_inicio,
        "titulo": Task.titulo,
    }
    ordenacao = None
    if ordenar:
        direcao = 1 if ordem == "asc" else -1
        ordenacao = sort((campos_ordenacao[ordenar], direcao))
    tarefas = await db.find_many(
        Model=Task,
        query=and_(*condicoes),
        sort=ordenacao,
        paginate=True,
        current_page=pagina,
        docs_per_page=por_pagina,)
    return tarefas
from app.core.database import db
from app.modules.tasks.models.task import EditarTarefa
from app.modules.users.models.user_db import User
from fastapi import HTTPException
from datetime import datetime, timezone
from app.modules.tasks.services.find_tasks import buscar_tarefa_com_acesso

# Edição parcial dos dados da tarefa: título, descrição, prioridade, datas, tags, recorrência.
async def task_update(id: str, dados: EditarTarefa, user: User):
    tarefa = await buscar_tarefa_com_acesso(id, user, "edicao")
    # Tarefa finalizada fica "congelada". Para mudar algo, primeiro reabre pela rota de status.
    if tarefa.status == "finalizado":
        raise HTTPException(status_code=409, detail="Tarefa finalizada não pode ser editada")
    # exclude_none=True: só os campos enviados entram; o que não veio continua como estava.
    mudancas = dados.model_dump(exclude_none=True)
    for campo, valor in mudancas.items():
        setattr(tarefa, campo, valor)
    # Essa checagem precisa ser feita aqui, DEPOIS de aplicar as mudanças: o EditarTarefa sozinho não
    # consegue validar, porque a pessoa pode mandar só uma das datas, e a outra está no banco.
    # Se der erro, nada foi salvo ainda (as mudanças só existiam na memória).
    if tarefa.data_inicio > tarefa.data_termino:
        raise HTTPException(status_code=422, detail="Data de inicio não pode ser maior que a de término")
    # Só barra prazo no passado se a pessoa MUDOU o prazo. Assim uma tarefa já atrasada
    # ainda pode ter o título ou a prioridade editados sem precisar mexer na data.
    if "data_termino" in mudancas and tarefa.data_termino < datetime.now(timezone.utc):
        raise HTTPException(status_code=422, detail="Data de término não pode estar no passado")
    await db.save(tarefa)
    return tarefa
from app.core.database import db
from app.modules.tasks.models.task import Task, TaskStatus
from fastapi import HTTPException
from app.modules.users.models.user_db import User
from app.modules.tasks.services.rules import pode_mudar, pode_finalizar
from app.modules.tasks.services.find_tasks import buscar_tarefa_com_acesso
from app.modules.tasks.services.recorrencia import montar_proxima_ocorrencia
from datetime import datetime, timezone

async def task_edit(status: TaskStatus, id: str, user: User): # Editar o status de uma tarefa puxando o id dela
    tarefa = await buscar_tarefa_com_acesso(id, user, "edicao")

    # 409 = conflito com o estado atual da tarefa.
    if not pode_mudar(tarefa.status, status):
        raise HTTPException(status_code=409, detail=f"Não é possível mudar de {tarefa.status} para {status}")
    if status == "finalizado" and not pode_finalizar(tarefa.subtarefas):
        raise HTTPException(status_code=409, detail="A tarefa tem subtarefas abertas")
    # concluida_em registra quando foi finalizada. Se a tarefa for reaberta, volta a None,
    # para não ficar uma data de conclusão "velha" numa tarefa que não está concluída.
    if status == "finalizado":
        tarefa.concluida_em = datetime.now(timezone.utc)
    else:
        tarefa.concluida_em = None


    # proxima = montar_proxima_ocorrencia(tarefa):. Ela monta a tarefa nova na memória, com as datas avançadas.
    # tarefa.proxima_ocorrencia_id = str(proxima.id): carimba a tarefa original com o id da nova. O str converte o id do pyodmongo para texto comum, que é o tipo do campo.
    tarefa.status = status
    # Só gera a próxima ocorrência se: está finalizando, a tarefa é recorrente e ainda não gerou uma.
    # A última condição é a trava contra duplicatas: finalizado -> em andamento -> finalizado de novo
    # não cria uma segunda cópia, porque proxima_ocorrencia_id já está preenchido.
    if status == "finalizado" and tarefa.recorrencia is not None and tarefa.proxima_ocorrencia_id is None:
        proxima = montar_proxima_ocorrencia(tarefa)
        # Salva a nova primeiro: o id dela é necessário para carimbar a original logo abaixo.
        await db.save(proxima)
        tarefa.proxima_ocorrencia_id = str(proxima.id)

    await db.save(tarefa)
    return tarefa

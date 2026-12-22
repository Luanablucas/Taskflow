from datetime import datetime, timezone
from app.modules.users.models.user_db import User
from app.modules.tasks.services.find_tasks import buscar_tarefa_com_acesso
from app.core.database import db

async def task_delete(id: str, user: User): #excluir uma tarefa
    # Só a dona pode excluir: convidados, mesmo com "edicao", recebem 403.
    tarefa = await buscar_tarefa_com_acesso(id, user, "dono")
    # Soft delete: não apaga o documento, só marca quando foi excluído. A tarefa some das listagens
    # (todas filtram deletado_em == None), mas pode voltar pela rota /restore.
    tarefa.deletado_em = datetime.now(timezone.utc)
    await db.save(tarefa)
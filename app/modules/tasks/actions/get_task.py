from app.modules.tasks.services.find_tasks import buscar_tarefa_com_acesso
from app.modules.users.models.user_db import User


async def get_task(id: str, user: User): #exibir uma única tarefa baseada no ID
    tarefa = await buscar_tarefa_com_acesso(id, user, "leitura")
    return tarefa



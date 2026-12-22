from app.modules.tasks.services.find_tasks import buscar_tarefa_com_acesso
from app.modules.users.models.user_db import User


# Para só ver a tarefa, basta o nível mais baixo ("leitura"): dono e convidados (leitura ou edição) passam.
async def get_task(id: str, user: User): # exibir uma única tarefa baseada no ID
    tarefa = await buscar_tarefa_com_acesso(id, user, "leitura")
    return tarefa



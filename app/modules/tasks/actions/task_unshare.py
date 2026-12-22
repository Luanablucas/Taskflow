from app.core.database import db
from app.modules.users.models.user_db import User
from app.modules.tasks.services.find_tasks import buscar_tarefa_com_acesso
from fastapi import HTTPException

# A list comprehension com filtro: é a mesma linha da action de compartilhar: "fique com todos, exceto essa pessoa". Lá, ela era o primeiro passo do upsert; aqui, ela é a operação inteira. Não precisa do append, porque ninguém entra.
async def task_unshare(id: str, user_id: str, user: User):
    # Só a dona remove convidados.
    tarefa = await buscar_tarefa_com_acesso(id, user, "dono")
    # A dona não está na lista de compartilhamentos (o acesso dela vem do owner_id), então "removê-la"
    # não faria nada. Respondemos 400 para deixar claro que o pedido não faz sentido.
    if user_id == tarefa.owner_id:
        raise HTTPException(status_code=400, detail="A dona da tarefa não pode ser removida")
    # Idempotente: se a pessoa não estava na lista, nada muda e a resposta continua 204.
    # Repetir o mesmo pedido sempre dá o mesmo resultado ("essa pessoa não tem acesso").
    tarefa.compartilhamentos = [c for c in tarefa.compartilhamentos if c.user_id != user_id]
    await db.save(tarefa)


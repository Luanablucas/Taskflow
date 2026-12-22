from app.core.database import db
from app.modules.tasks.models.task import Task
from app.modules.users.models.user_db import User
from pyodmongo.queries import and_
from fastapi import HTTPException
from app.modules.tasks.services.rules import nivel_de_acesso, tem_acesso

# Porta de entrada única para "buscar UMA tarefa e checar se o usuário pode mexer nela".
# Todas as actions que trabalham com /{id} passam por aqui, cada uma dizendo o nível mínimo
# (leitura, edicao ou dono). Centralizar evita esquecer a checagem de permissão em alguma rota.
async def buscar_tarefa_com_acesso(id: str, user: User, minimo: str) -> Task:
    # Busca só pelo id (sem filtrar o dono), porque convidados também podem acessar.
    # Tarefas na lixeira (soft delete) ficam de fora: para o resto da API elas "não existem".
    tarefa = await db.find_one(
        Model=Task,
        query=and_(Task.id == id, Task.deletado_em == None),
    )
    if tarefa is None:
        raise HTTPException(status_code=404, detail="Tarefa não encontrada")

    acesso = nivel_de_acesso(tarefa.owner_id, tarefa.compartilhamentos, str(user.id))
    # Sem nenhum acesso: 404 (e não 403) de propósito. Assim quem não tem acesso não consegue
    # nem descobrir que a tarefa existe; a resposta é igual à de um id que não existe.
    if acesso is None:
        raise HTTPException(status_code=404, detail="Tarefa não encontrada")

    # Tem algum acesso, mas não o suficiente (ex.: convidada com "leitura" tentando editar): 403.
    # Aqui já não há segredo a esconder, porque a pessoa já consegue ver a tarefa.
    # A ordem das checagens importa: primeiro "existe e eu enxergo?", depois "posso fazer isso?".
    if not tem_acesso(acesso, minimo):
        raise HTTPException(status_code=403, detail="Você não tem permissão para essa ação")

    return tarefa


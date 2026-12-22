from app.core.database import db
from app.modules.tasks.models.task import Task
from app.modules.users.models.user_db import User
from pyodmongo.queries import and_

# Lista as tarefas que OUTRAS pessoas compartilharam com o usuário logado.
# É a resposta para a pergunta "em quais tarefas eu sou convidada?".

async def get_shared_tasks(user: User, pagina: int = 1, por_pagina: int = 10):
    return await db.find_many(
        Model=Task,
        query=and_(
            #O próprio banco percorre as listas e só devolve as tarefas em que o usuário
            # aparece como convidado. 
            Task.compartilhamentos.user_id == str(user.id),
            Task.deletado_em == None,
        ),
        paginate=True,
        current_page=pagina,
        docs_per_page=por_pagina,
    )




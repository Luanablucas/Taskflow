from app.core.database import db
from app.modules.tasks.models.task import Task
from app.modules.users.models.user_db import User
from pyodmongo.queries import and_

# Lista as tarefas que OUTRAS pessoas compartilharam com o usuário logado.
# É a resposta para a pergunta "em quais tarefas eu sou convidada?".
# Aqui NÃO há filtro por owner_id, de propósito: as tarefas buscadas são de outras pessoas.
# Quem garante a segurança é a própria condição abaixo (só vem tarefa em que eu estou na lista).

async def get_shared_tasks(user: User, pagina: int = 1, por_pagina: int = 10):
    return await db.find_many(
        Model=Task,
        query=and_(
            # O próprio banco percorre as listas e só devolve as tarefas em que o usuário
            # aparece como convidado. 
            # O pyodmongo transforma isso em "compartilhamentos.user_id" (notação de ponto do Mongo),
            # que dá match se QUALQUER item da lista tiver esse user_id.
            Task.compartilhamentos.user_id == str(user.id),
            Task.deletado_em == None,
        ),
        paginate=True,
        current_page=pagina,
        docs_per_page=por_pagina,
    )




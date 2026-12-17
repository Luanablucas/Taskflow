from app.core.database import db
from app.modules.tasks.models.task import Task

async def get_stats(user): #Recebe o usuário logado

    #Pipeline é uma lista em python. Cada item da lista é um etapa.
    pipeline = [

        # Etapa 1: (Filtrar) Só passam os documentos que cumprem TODAS as condições do dicionário.
        {"$match": {"owner_id": str(user.id), "deletado_em": None}},

        #Etapa 2: (Agrupar e contar) Recebe as 3 tarefas que sobraram:
        {"$group":{"_id": "$status", "quantidade": {"$sum": 1}}},

    # Fim da lista: A pipeline ainda não rodou. Até aqui ela é só uma receita.
    ]

    # Rodando a pipeline
    resultado = await db._db[Task._collection].aggregate(pipeline).to_list(length=None)

    # Montando a resposta
    por_status = {"nao iniciado": 0, "em andamento": 0, "finalizado": 0}
    for item in resultado:
        por_status[item["_id"]] = item["quantidade"]

    return {"por_status": por_status}
    # Devolve o painel dentro de um dicionário. Ele está "embrulhado" em uma chave "por_status" porque, vão entrar outras chaves ao lado.


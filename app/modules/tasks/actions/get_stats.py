from app.core.database import db
from app.modules.tasks.models.task import Task
from datetime import datetime, timezone

# Transforma o que $group devolve em um dicionário completo, com zero nas chaves que não vieram no banco.
def preencher(grupos, chaves):
    contagem = {chave: 0 for chave in chaves}
    for item in grupos:
        contagem[item["_id"]] = item["quantidade"]
    return contagem

# Painel de estatísticas. Usa uma aggregation do Mongo em vez de buscar todas as tarefas 
async def get_stats(user): # Recebe o usuário logado
    agora = datetime.now(timezone.utc)
    # Pipeline é uma lista em python. Cada item da lista é um etapa.
    pipeline = [

        # Etapa 1: (Filtrar) Só passam os documentos que cumprem TODAS as condições do dicionário.
        {"$match": {"owner_id": str(user.id), "deletado_em": None}},

        # Etapa 2: (O pipeline) Faz 3 contagens em paralelo sobre as mesmas tarefas
        {"$facet": {
            # Sub-pipeline: Um grupo para casa status, somando 1 por tarefa
            "por_status": [
                {"$group": {"_id": "$status", "quantidade": {"$sum": 1}}},
            ],
            # Sub-pipeline: Mesma coisa, porém agrupando pelo campo de nivel_prioridade
            "por_prioridade": [
                {"$group": {"_id": "$nivel_prioridade", "quantidade": {"$sum": 1}}},
            ],
            # Sub-pipeline: Agrupa pelas atrasadas.
            # O $count conta quantas tarefas chegaram até ali, e devolve [{"quantidade": 1}]. Se nenhuma chegasse, devolveria [], uma lista vazia, e não um zero. Isso importa mais adiante.
            "atrasadas": [
                {"$match": {"data_termino": {"$lt": agora}, "status": {"$ne": "finalizado"}}},
                {"$count": "quantidade"},
            ]
         }},
       ]
    # Fim da lista: A pipeline ainda não rodou. Até aqui ela é só uma receita.
    
    # Rodando a pipeline
    # O pyodmongo não tem um atalho para aggregate, então usamos a coleção "crua" do driver (db)
   
    resultado = await db._db[Task._collection].aggregate(pipeline).to_list(length=None)

    # O $facet junta tudo num único documento, então a lista tem um item só. O [0] tira esse item da lista.
    resultado = resultado[0]

    # Montando a resposta

    # Garante todas as chaves no painel, mesmo as que estão em 0
    por_status = preencher(resultado["por_status"], ["nao iniciado", "em andamento", "finalizado"])
    por_prioridade = preencher(resultado["por_prioridade"], ["baixa", "media", "alta"])

    # O $count devolve lista vazia quando não há atrasadas, então usamos 0
    atrasadas = resultado["atrasadas"][0]["quantidade"] if resultado["atrasadas"] else 0

    # total: cada tarefa tem um status só, então somar os status dá o total
    
    return {
        "total": sum(por_status.values()),
        "por_status": por_status,
        "por_prioridade": por_prioridade,
        "atrasadas": atrasadas,
    }

   


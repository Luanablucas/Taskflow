from app.modules.tasks.models.task import Task
from app.modules.users.models.user_db import User
from app.core.database import db
from pyodmongo.queries import and_, text, sort
from app.utils.string import to_lower_case
from datetime import datetime, timezone

# Lista as tarefas APENAS do usuário logado.
# Todos os filtros são opcionais: cada filtro enviado vira mais uma condição na lista,
# e no final tudo é juntado com and_ (a tarefa precisa cumprir todas).
async def get_tasks(user: User, status=None, busca=None, prioridade=None, pagina=1, por_pagina=10, atrasadas=None,tag=None, ordenar=None, ordem ="asc"):  
    # Condições que valem sempre: só as minhas tarefas e só as que não estão na lixeira.
    condicoes = [Task.owner_id == str(user.id), Task.deletado_em == None]
    if status:
        condicoes.append(Task.status == status)
    if  prioridade:
        condicoes.append(Task.nivel_prioridade == prioridade)
    if tag:
        # As tags são salvas em minúsculas, então a busca também precisa ser em minúsculas para bater.
        tag = to_lower_case(tag)
        # tags é uma lista, mas "tags == tag" funciona: no Mongo, comparar uma lista com um valor
        # significa "a lista CONTÉM esse valor". 
        condicoes.append(Task.tags == tag)    # ← recoloque esta linha
    if atrasadas:
        # Mesma regra do campo calculado "atrasada" (rules.esta_atrasada), só que escrita como consulta,
        # para o banco filtrar. Não dá para filtrar pelo computed_field, porque ele não existe no banco.
        condicoes.append(Task.data_termino < datetime.now(timezone.utc))
        condicoes.append(Task.status != "finalizado")
    if busca:
        # text() usa o índice de texto (titulo + descricao) declarado na Task. 
        condicoes.append(text(busca))

    # O tipo TaskOrdenacao no router já garante que só chegam esses três nomes.
    campos_ordenacao = {
        "data_termino": Task.data_termino,
        "data_inicio": Task.data_inicio,
        "titulo": Task.titulo,
    }
    ordenacao = None # sem ordenar, o Mongo devolve na ordem dele
    if ordenar:
        # No Mongo, 1 = crescente e -1 = decrescente.
        direcao = 1 if ordem == "asc" else -1
        ordenacao = sort((campos_ordenacao[ordenar], direcao))
    # Sempre paginado, para nunca devolver milhares de tarefas de uma vez.
    # Com paginate=True o pyodmongo devolve {current_page, page_quantity, docs_quantity, docs},
    # e não uma lista simples. O * "desempacota" a lista: and_(a, b, c) em vez de and_([a, b, c]).
    tarefas = await db.find_many(
        Model=Task,
        query=and_(*condicoes),
        sort=ordenacao,
        paginate=True,
        current_page=pagina,
        docs_per_page=por_pagina,)
    return tarefas
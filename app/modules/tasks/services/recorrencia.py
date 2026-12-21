from app.modules.tasks.models.task import Task, Subtarefa
from app.modules.tasks.services.rules import proxima_data

def montar_proxima_ocorrencia(tarefa: Task) ->  Task:
    return Task(
        titulo=tarefa.titulo,
        descricao=tarefa.descricao,
        nivel_prioridade=tarefa.nivel_prioridade,
        tags=tarefa.tags,
        recorrencia=tarefa.recorrencia,
        owner_id=tarefa.owner_id,
        data_inicio=proxima_data(tarefa.data_inicio, tarefa.recorrencia),
        data_termino=proxima_data(tarefa.data_termino, tarefa.recorrencia),
        subtarefas=[Subtarefa(titulo=sub.titulo) for sub in tarefa.subtarefas],
    )

# Os 6 primeiros campos (do titulo ao owner_id): são copiados direto da original.
# O recorrencia=tarefa.recorrencia é o que mantém a cadeia: a próxima também é recorrente, e, ao ser finalizada, vai gerar a seguinte.
# O owner_id garante que a tarefa nova pertence à mesma pessoa.
# As duas datas: cada uma avança com a proxima_data. Como as duas andam o mesmo pulo, a duração da tarefa se mantém. Se a original ia das 9h às 10h de uma segunda, a próxima vai das 9h às 10h da segunda seguinte.
# subtarefas=[Subtarefa(titulo=sub.titulo) for sub in tarefa.subtarefas]: é uma list comprehension, como aquela do preencher na Fase 8, mas gerando uma lista em vez de um dicionário. Em português: "para cada subtarefa da original, crie uma Subtarefa nova, com o mesmo título". Como só o título é passado, as outras propriedades usam os valores padrão do model:
# o concluida volta para False (desmarcada);
# o id é novo (o default_factory gera outro ObjectId).

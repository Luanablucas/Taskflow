# Teste puro de montar_proxima_ocorrencia: monta (sem salvar no banco) a próxima tarefa de uma série recorrente.
from datetime import datetime, timezone
from app.modules.tasks.models.task import Task, Subtarefa
from app.modules.tasks.services.recorrencia import montar_proxima_ocorrencia

# Auxiliar: uma tarefa semanal já finalizada, com subtarefa concluída e datas fixas (segunda, 01/03/2027, das 9h às 10h).
# Cria o objeto Task só em memória: nada vai para o banco.
def criar_tarefa_semanal():
    return Task(
        titulo="Reunião de equipe",
        descricao="Toda segunda",
        nivel_prioridade="media", 
        data_inicio=datetime(2027, 3, 1, 9, tzinfo=timezone.utc),
        data_termino=datetime(2027, 3, 1, 10, tzinfo=timezone.utc),
        tags=["trabalho"],
        recorrencia="semanal",
        owner_id="dono123",
        status="finalizado",
        subtarefas=[Subtarefa(titulo="Preparar pauta", concluida=True)],

    )

# As duas datas andam 7 dias, mantendo o mesmo horário (e a mesma duração).
def test_proxima_ocorrencia_avanca_as_datas():
    proxima = montar_proxima_ocorrencia(criar_tarefa_semanal())
    assert proxima.data_inicio == datetime(2027, 3, 8, 9, tzinfo=timezone.utc)
    assert proxima.data_termino == datetime(2027, 3, 8, 10, tzinfo=timezone.utc)

# Copia os dados da original, mas "recomeça": status volta a "nao iniciado", sem concluida_em
# e sem id (o id só passa a existir quando a tarefa for salva no banco).
def test_proxima_ocorrencia_copia_os_dados_e_recomeca():
    proxima = montar_proxima_ocorrencia(criar_tarefa_semanal())
    assert proxima.titulo == "Reunião de equipe"
    assert proxima.recorrencia == "semanal"
    assert proxima.owner_id == "dono123"
    assert proxima.status == "nao iniciado"
    assert proxima.concluida_em is None
    assert proxima.id is None

# As subtarefas vêm junto, mas desmarcadas.
def test_proxima_ocorrencia_desmarca_subtarefas():
    proxima = montar_proxima_ocorrencia(criar_tarefa_semanal())
    assert proxima.subtarefas[0].titulo == "Preparar pauta"
    assert proxima.subtarefas[0].concluida is False
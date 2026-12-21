from datetime import datetime, timezone
from app.modules.tasks.models.task import Task, Subtarefa
from app.modules.tasks.services.recorrencia import montar_proxima_ocorrencia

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

def test_proxima_ocorrencia_avanca_as_datas():
    proxima = montar_proxima_ocorrencia(criar_tarefa_semanal())
    assert proxima.data_inicio == datetime(2027, 3, 8, 9, tzinfo=timezone.utc)
    assert proxima.data_termino == datetime(2027, 3, 8, 10, tzinfo=timezone.utc)

def test_proxima_ocorrencia_copia_os_dados_e_recomeca():
    proxima = montar_proxima_ocorrencia(criar_tarefa_semanal())
    assert proxima.titulo == "Reunião de equipe"
    assert proxima.recorrencia == "semanal"
    assert proxima.owner_id == "dono123"
    assert proxima.status == "nao iniciado"
    assert proxima.concluida_em is None
    assert proxima.id is None

def test_proxima_ocorrencia_desmarca_subtarefas():
    proxima = montar_proxima_ocorrencia(criar_tarefa_semanal())
    assert proxima.subtarefas[0].titulo == "Preparar pauta"
    assert proxima.subtarefas[0].concluida is False
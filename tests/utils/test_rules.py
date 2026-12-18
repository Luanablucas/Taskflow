from app.modules.tasks.services.rules import pode_mudar, pode_finalizar
from app.modules.tasks.models.task import Subtarefa
from datetime import datetime, timezone
from app.modules.tasks.services.rules import esta_atrasada 
from app.modules.tasks.services.rules import proxima_data

AGORA = datetime(2026, 6, 15, tzinfo=timezone.utc)
ONTEM = datetime(2026, 6, 14, tzinfo=timezone.utc)
AMANHA = datetime(2026, 6, 16, tzinfo=timezone.utc)

def test_nao_iniciado_pode_ir_para_em_andamento():
    assert pode_mudar("nao iniciado", "em andamento") is True

def test_nao_iniciado_nao_pode_ir_para_finalizado():
    assert pode_mudar("nao iniciado", "finalizado") is False

def test_em_andamento_pode_ir_para_nao_iniciado():
    assert pode_mudar("em andamento", "nao iniciado") is True

def test_em_andamento_pode_ir_para_finalizado():
    assert pode_mudar("em andamento", "finalizado") is True

def test_finalizado_pode_ir_para_em_andamento():
    assert pode_mudar("finalizado", "em andamento") is True

def test_finalizado_nao_pode_ir_para_nao_iniciado():
    assert pode_mudar("finalizado", "nao iniciado") is False

def test_nao_iniciado_nao_pode_para_nao_iniciado():
    assert pode_mudar("nao iniciado", "nao iniciado") is False

def test_em_andamento_nao_pode_para_em_andamento():
    assert pode_mudar("em andamento", "em andamento") is False

def test_finalizado_nao_pode_para_finalizado():
    assert pode_mudar("finalizado", "finalizado") is False

def test_pode_finalizar_sem_subtarefas():
    assert pode_finalizar([]) is True

def test_pode_finalizar_com_todas_concluidas():
    assert pode_finalizar([Subtarefa(titulo="a", concluida=True)]) is True

def test_nao_pode_finalizar_com_subtarefa_aberta():
    assert pode_finalizar([Subtarefa(titulo="a", concluida=True), Subtarefa(titulo="b")]) is False

def test_atrasada_quando_termino_passou():
    assert esta_atrasada(ONTEM, "nao iniciado", AGORA) is True

def test_nao_atrasada_quando_termino_no_futuro():
    assert esta_atrasada(AMANHA, "nao iniciado", AGORA) is False

def test_finalizada_nunca_esta_atrasada():
    assert esta_atrasada(ONTEM, "finalizado", AGORA) is False 

def test_proxima_data_diaria():
    data = datetime(2027, 3, 10, tzinfo=timezone.utc)
    assert proxima_data(data, "diaria") == datetime(2027, 3, 11, tzinfo=timezone.utc)

def test_proxima_data_semanal():
    data = datetime(2027, 3, 10, tzinfo=timezone.utc)
    assert proxima_data(data, "semanal") == datetime(2027, 3, 17, tzinfo=timezone.utc)  

def test_proxima_data_mensal():
    data = datetime(2027, 3, 10, tzinfo=timezone.utc)
    assert proxima_data(data, "mensal") == datetime(2027, 4, 10, tzinfo=timezone.utc)

def test_proxima_data_mensal_no_fim_do_mes():
    data = datetime(2027, 1, 31, tzinfo=timezone.utc)
    assert proxima_data(data, "mensal") == datetime(2027, 2, 28, tzinfo=timezone.utc)
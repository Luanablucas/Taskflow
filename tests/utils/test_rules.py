from app.modules.tasks.services.rules import  pode_mudar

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
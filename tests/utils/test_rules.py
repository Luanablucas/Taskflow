# Testes puros das regras de negócio das tarefas (services/rules.py): sem API e sem banco.
# Como as regras ficam em funções simples (recebem valores, devolvem o resultado), dá para testar
# cada caso em uma linha. Datas fixas (AGORA, ONTEM, AMANHA) deixam o resultado igual em qualquer dia.
from app.modules.tasks.services.rules import pode_mudar, pode_finalizar
from app.modules.tasks.models.task import Subtarefa, Compartilhamento
from datetime import datetime, timezone
from app.modules.tasks.services.rules import esta_atrasada 
from app.modules.tasks.services.rules import proxima_data
from app.modules.tasks.services.rules import nivel_de_acesso, tem_acesso

AGORA = datetime(2026, 6, 15, tzinfo=timezone.utc)
ONTEM = datetime(2026, 6, 14, tzinfo=timezone.utc)
AMANHA = datetime(2026, 6, 16, tzinfo=timezone.utc)

# --- Transições de status ---
# Cobre todas as combinações: as permitidas, as proibidas (pular etapa, voltar de finalizado para o início)
# e "mudar para o mesmo status", que também é recusado.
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

# --- Pode finalizar? ---
# Só pode finalizar com todas as subtarefas concluídas. Sem subtarefas também pode (all() de lista vazia é True).
def test_pode_finalizar_sem_subtarefas():
    assert pode_finalizar([]) is True

def test_pode_finalizar_com_todas_concluidas():
    assert pode_finalizar([Subtarefa(titulo="a", concluida=True)]) is True

def test_nao_pode_finalizar_com_subtarefa_aberta():
    assert pode_finalizar([Subtarefa(titulo="a", concluida=True), Subtarefa(titulo="b")]) is False

# --- Atrasada ---
# Atrasada = término já passou E não está finalizada. O "agora" vem por parâmetro para o teste controlar o tempo.
def test_atrasada_quando_termino_passou():
    assert esta_atrasada(ONTEM, "nao iniciado", AGORA) is True

def test_nao_atrasada_quando_termino_no_futuro():
    assert esta_atrasada(AMANHA, "nao iniciado", AGORA) is False

def test_finalizada_nunca_esta_atrasada():
    assert esta_atrasada(ONTEM, "finalizado", AGORA) is False 

# --- Próxima data da recorrência ---
def test_proxima_data_diaria():
    data = datetime(2027, 3, 10, tzinfo=timezone.utc)
    assert proxima_data(data, "diaria") == datetime(2027, 3, 11, tzinfo=timezone.utc)

def test_proxima_data_semanal():
    data = datetime(2027, 3, 10, tzinfo=timezone.utc)
    assert proxima_data(data, "semanal") == datetime(2027, 3, 17, tzinfo=timezone.utc)  

def test_proxima_data_mensal():
    data = datetime(2027, 3, 10, tzinfo=timezone.utc)
    assert proxima_data(data, "mensal") == datetime(2027, 4, 10, tzinfo=timezone.utc)

# Caso difícil: 31/01 + 1 mês. Fevereiro não tem dia 31, então o relativedelta para no último dia (28/02),
# em vez de dar erro ou pular para março.
def test_proxima_data_mensal_no_fim_do_mes():
    data = datetime(2027, 1, 31, tzinfo=timezone.utc)
    assert proxima_data(data, "mensal") == datetime(2027, 2, 28, tzinfo=timezone.utc)

# --- Níveis de acesso (compartilhamento) ---
# Lista de exemplo: maria pode editar, joao só ler. A dona da tarefa nos testes é "ana".
COMPARTILHAMENTOS = [
    Compartilhamento(user_id="maria", permissao="edicao"),
    Compartilhamento(user_id="joao", permissao="leitura"),
]

# nivel_de_acesso(dono, compartilhamentos, quem_pediu): a dona é sempre "dono", sem nem olhar a lista.
def test_dono_tem_acesso_de_dono():
    assert nivel_de_acesso("ana", COMPARTILHAMENTOS, "ana") == "dono"

def test_compartilhamento_tem_a_permissao_da_lista():
    assert nivel_de_acesso("ana", COMPARTILHAMENTOS, "maria") == "edicao"
    assert nivel_de_acesso("ana", COMPARTILHAMENTOS, "joao") == "leitura"

# Quem não é dono nem está na lista: None (a API transforma isso em 404).
def test_estranho_nao_tem_acesso():
    assert nivel_de_acesso("ana", COMPARTILHAMENTOS, "pedro") is None


# tem_acesso(o_que_tenho, o_minimo_exigido): os níveis são uma escada (leitura < edicao < dono),
# então quem tem um nível pode tudo que os de baixo podem, mas nada dos de cima.
def test_edicao_pode_ler():
    assert tem_acesso("edicao", "leitura") is True


def test_leitura_nao_pode_editar():
    assert tem_acesso("leitura", "edicao") is False


def test_edicao_nao_pode_o_que_so_o_dono_pode():
    assert tem_acesso("edicao", "dono") is False
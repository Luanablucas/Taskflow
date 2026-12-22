# Teste puro (sem banco) do cálculo de quantos minutos faltam para a conta desbloquear.
# AGORA é uma data fixa: passar o "agora" como parâmetro (em vez de usar datetime.now() lá dentro)
# deixa o resultado sempre igual, em qualquer dia que o teste rodar.
from datetime import datetime, timedelta, timezone
from app.modules.users.services.bloqueio import minutos_restantes

AGORA = datetime(2026, 6, 15, 12, 0, tzinfo=timezone.utc)


# Faltando 14min10s, a resposta é 15 (arredonda para cima): arredondar para baixo faria a pessoa voltar cedo e levar outro 423.
def test_minutos_restantes_arredonda_para_cima():
    bloqueado_ate = AGORA + timedelta(minutes=14, seconds=10)
    assert minutos_restantes(bloqueado_ate, AGORA) == 15

from datetime import datetime, timedelta, timezone
from app.modules.users.services.bloqueio import minutos_restantes

AGORA = datetime(2026, 6, 15, 12, 0, tzinfo=timezone.utc)


def test_minutos_restantes_arredonda_para_cima():
    bloqueado_ate = AGORA + timedelta(minutes=14, seconds=10)
    assert minutos_restantes(bloqueado_ate, AGORA) == 15

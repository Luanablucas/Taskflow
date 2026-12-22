from app.utils.string import to_lower_case
from datetime import timezone

# Funções de "limpeza" usadas pelos validadores dos models (task.py).
# Ficam num arquivo separado porque são usadas por mais de um model (CriarTarefa e EditarTarefa),
# evitando repetir a mesma lógica.

# Aceita None porque no EditarTarefa as tags são opcionais (None = "não mexer nas tags").
def tags_em_minusculas(tags):
    if tags is None:
        return None
    return [to_lower_case(tag) for tag in tags]

# Data sem fuso ("naive") é tratada como UTC. Isso acontece quando o cliente manda "2026-05-10T09:00"
# sem o "Z", e também nas datas que voltam do Mongo. Sem isso, comparar com datetime.now(timezone.utc)
# daria erro no Python ("can't compare offset-naive and offset-aware datetimes").
# Data que já tem fuso é devolvida como veio.
def garantir_utc(data):
        if data is None:
             return None
        if data.tzinfo is None:
            return data.replace(tzinfo=timezone.utc)
        return data
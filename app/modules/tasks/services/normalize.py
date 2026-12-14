from app.utils.string import to_lower_case
from datetime import timezone

def tags_em_minusculas(tags):
    if tags is None:
        return None
    return [to_lower_case(tag) for tag in tags]

def garantir_utc(data):
        if data is None:
             return None
        if data.tzinfo is None:
            return data.replace(tzinfo=timezone.utc)
        return data
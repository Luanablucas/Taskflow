# Usada nos validators de e-mail e no login para guardar e buscar e-mails sempre em minúsculas.
# Assim 'Ana@Email.com' e 'ana@email.com' são o mesmo usuário, e não dá para criar duas contas só mudando maiúsculas.
def to_lower_case(value: str) -> str:
    return value.lower()
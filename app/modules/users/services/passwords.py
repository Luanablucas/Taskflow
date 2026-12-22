from passlib.context import CryptContext

# O CryptContext do passlib faz o hash com bcrypt. O bcrypt é lento de propósito e mistura um 'sal' aleatório em cada hash:
# a mesma senha gera hashes diferentes, e testar milhões de senhas contra um banco vazado fica muito caro.
pwd_context = CryptContext(schemes=["bcrypt"])

# Regras de senha forte. Lança ValueError (e não HTTPException) porque é chamada dentro dos field_validator do Pydantic:
# o Pydantic transforma esse ValueError numa resposta 422 com a mensagem.
def validate_password(password: str):
    if not any(c.isupper() for c in password):
        raise ValueError("A senha deve conter pelo menos uma letra maiúscula.")
    if not any(c.islower() for c in password):
        raise ValueError("A senha deve conter pelo menos uma letra minúscula.")
    if not any(c.isdigit() for c in password):
        raise ValueError("A senha deve conter pelo menos um número.")
    if len(password) < 8:
        raise ValueError("A senha deve ter pelo menos 8 caracteres.")
    return password

def hash_password(password: str):
    return pwd_context.hash(password)

# O hash não dá para 'desfazer'. Para conferir, o passlib calcula o hash da senha digitada usando o mesmo sal
# que está guardado dentro do hash salvo e compara os dois.
def verify_password(password: str, hash: str):
    return pwd_context.verify(password, hash)



        
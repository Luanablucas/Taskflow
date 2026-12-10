from passlib.context import CryptContext

pwd_context = CryptContext(schemes=["bcrypt"])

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

def verify_password(password: str, hash: str):
    return pwd_context.verify(password, hash)



        
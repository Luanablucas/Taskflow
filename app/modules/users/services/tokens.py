import secrets
import hashlib

# Recebe um token, em texto.
def calcular_hash(token: str) -> str:

    # Transforma o texto em bytes, calcula o SHA-256 e devolve o has como texto.
    return hashlib.sha256(token.encode("utf-8")).hexdigest()

# Sem parâmetros: Ela não precisa de nada para funcionar, inventa o token sozinha
def gerar_token() -> tuple[str, str]: # Uma tupla é parecida com uma lista, mas não pode ser alterada depois de criada.
    token = secrets.token_urlsafe(32) # Gera um token puro
    return token, calcular_hash(token)


import secrets
import hashlib

# Códigos aleatórios da API: refresh token, reset de senha e verificação de e-mail.
# Regra: o código puro vai para o usuário e só o hash fica no banco. Se o banco vazar, os hashes não servem para entrar.
# SHA-256 simples (sem bcrypt) basta aqui: o código é longo e aleatório, impossível de adivinhar por tentativa,
# e um hash sem sal dá sempre o mesmo resultado, o que permite buscar no banco pelo token_hash.
#
# Recebe um token, em texto.
def calcular_hash(token: str) -> str:

    # Transforma o texto em bytes, calcula o SHA-256 e devolve o has como texto.
    return hashlib.sha256(token.encode("utf-8")).hexdigest()

# Sem parâmetros: Ela não precisa de nada para funcionar, inventa o token sozinha
def gerar_token() -> tuple[str, str]: # Uma tupla é parecida com uma lista, mas não pode ser alterada depois de criada.
    # O módulo secrets (e não o random) gera valores imprevisíveis, próprios para segurança. 32 bytes viram ~43 caracteres seguros para URL.
    token = secrets.token_urlsafe(32) # Gera um token puro
    return token, calcular_hash(token)


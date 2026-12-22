# Testes da regra de senha forte (validate_password). São testes "puros": chamam a função direto,
# sem API e sem banco, por isso são simples e rápidos. É por isso que as regras ficam em funções separadas.
# pytest.raises(ValueError, match=...) confere que a função lança o erro E que a mensagem é a esperada
# (o match procura esse texto dentro da mensagem). Cada teste quebra só uma regra por vez.
import pytest
from app.modules.users.services.passwords import validate_password

# Senha válida volta sem mudança.
def test_validate_password_valida_senha():
    password = "Senha123"
    result = validate_password(password)
    assert result == password

def test_validate_password_lanca_erro_para_senha_invalida_numero():
    with pytest.raises(ValueError, match="A senha deve conter pelo menos um número."):
        validate_password("Luanateste")

def test_validate_password_lanca_erro_para_senha_invalida_maiuscula():
    with pytest.raises(ValueError, match="A senha deve conter pelo menos uma letra maiúscula."):
        validate_password("luanateste123")

def test_validate_password_lanca_erro_para_senha_invalida_minuscula():
    with pytest.raises(ValueError, match="A senha deve conter pelo menos uma letra minúscula."):
        validate_password("LUANATESTE123")

def test_validate_password_lanca_erro_para_senha_invalida_tamanho():
    with pytest.raises(ValueError, match="A senha deve ter pelo menos 8 caracteres."):
        validate_password("Luana1")
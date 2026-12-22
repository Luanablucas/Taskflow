# Teste puro do to_lower_case, usado para padronizar e-mails e tags em minúsculas
# (assim "LuAnA@GMAIL.com" e "luana@gmail.com" contam como o mesmo e-mail).
from app.utils.string import to_lower_case

def test_to_lower_case_deixa_minuscula():
    result = to_lower_case("LuAnA@GMAIL.com")
    assert result == "luana@gmail.com"


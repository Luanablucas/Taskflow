from app.utils.string import to_lower_case

def test_to_lower_case_deixa_minuscula():
    result = to_lower_case("LuAnA@GMAIL.com")
    assert result == "luana@gmail.com"


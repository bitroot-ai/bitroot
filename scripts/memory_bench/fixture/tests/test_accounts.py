from shopcore import accounts


def test_register_lowercases_email():
    c = accounts.register("  Ada@Example.COM ")
    assert c.email == "ada@example.com"

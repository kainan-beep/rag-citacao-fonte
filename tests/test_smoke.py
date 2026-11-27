"""Teste de fumaça: garante que o pacote importa e o pytest está configurado."""


def test_src_package_imports():
    import src

    assert src is not None

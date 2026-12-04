"""A imagem Docker não pode levar segredo nem material privado, e não roda como root."""

from pathlib import Path

ROOT = Path(__file__).parent.parent


def lines(name: str) -> list[str]:
    text = (ROOT / name).read_text("utf-8")
    return [s.strip() for s in text.splitlines() if s.strip() and not s.startswith("#")]


def test_dockerignore_keeps_secrets_private_data_and_local_dbs_out():
    ignored = lines(".dockerignore")
    for must in (".env", "assets/data/private", "*.db", ".venv", ".git"):
        assert must in ignored, must


def test_dockerfile_pins_base_runs_as_non_root_and_caches_model_outside_image():
    df = lines("Dockerfile")
    base = next(s for s in df if s.startswith("FROM "))
    assert ":" in base and "latest" not in base  # versão fixa: o mesmo build hoje e daqui a 1 ano
    assert any(s.startswith("USER ") and "root" not in s for s in df)
    assert any("FASTEMBED_CACHE_PATH" in s for s in df)  # 2,2 GB do modelo fora da imagem
    assert not any(s.startswith("COPY . ") for s in df)  # copia só o necessário

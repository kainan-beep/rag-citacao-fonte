"""O resultado do router-eval fica salvo: o número do README precisa de um arquivo de prova."""

import json

from src.eval.router_eval import save_result

ROWS = [
    {"message": "O que é habeas corpus?", "ok": True},
    {"message": "faz outra", "ok": False},
]


def test_save_result_writes_model_accuracy_and_rows(tmp_path):
    path = save_result(ROWS, "groq:modelo", tmp_path, date="2026-12-04")

    assert path == tmp_path / "router-2026-12-04.json"
    data = json.loads(path.read_text("utf-8"))
    assert data["model"] == "groq:modelo"
    assert data["accuracy"] == "1/2"
    assert data["rows"] == ROWS

"""Embeddings locais: o texto não sai da máquina (material com direito autoral).

Usa o fastembed (modelos ONNX, sem PyTorch). Modelo padrão: multilingual-e5-large,
que entende português e lê até 512 tokens, o bastante para uma página de PDF inteira
(os modelos menores cortam em 128 tokens e perderiam o fim da página).

É o padrão (EMBED_PROVIDER=local). EMBED_PROVIDER=gemini usa a API do Google. Como vetores
de modelos diferentes não se comparam, cada provedor tem os seus arquivos de banco.

Limite do "não sei": a busca só aceita trechos a uma distância de até X da pergunta. Esse X
depende do modelo (cada um espalha os vetores de um jeito). Usar o X de outro modelo não dá
erro nenhum: só faz o RAG responder perguntas fora do material. Por isso o limite é
calibrado por modelo, e um modelo sem calibração falha na hora (UncalibratedModel).
"""

import os
from collections.abc import Iterable

DEFAULT_LOCAL_MODEL = "intfloat/multilingual-e5-large"

# Calibrado com `python -m src.cli calibrate` (ver document/results/threshold-*.json):
# gemini (2026-11-27): perguntas do material até 0,28; fora do tema a partir de 0,39.
# e5-large (2026-12-04): perguntas do material até 0,182; fora do tema a partir de 0,187.
DISTANCE_LIMITS = {
    "gemini-embedding-001": 0.35,
    "intfloat/multilingual-e5-large": 0.184,
}


# k dinâmico: até onde, a partir do melhor trecho, os outros também vão ao LLM. Depende da
# escala de distância de cada modelo, como o limite acima; modelo fora daqui usa o k fixo.
# e5: calibrado nas 27 perguntas do eval (document/results/dynamic-k-2026-12-05.json).
DYNAMIC_K_WINDOWS = {
    "intfloat/multilingual-e5-large": 0.03,
}


def window_for(model: str) -> float | None:
    return DYNAMIC_K_WINDOWS.get(model)


class UncalibratedModel(ValueError):
    """Modelo de embedding sem limite de distância medido para ele."""


def _valid_limit(raw: str) -> float:
    """Distância de cosseno vai de 0 a 2. Fora disso (ou nan/inf), o "não sei" quebraria calado."""
    try:
        value = float(raw)
    except ValueError:
        value = float("nan")
    if not 0 < value <= 2:  # nan também cai aqui: toda comparação com nan é falsa
        raise ValueError(f"RAG_DISTANCE_LIMIT={raw!r} inválido: use um número entre 0 e 2")
    return value


def max_distance_for(model: str) -> float:
    # O limite também depende do acervo: índice maior que o público pede limite próprio,
    # medido com `scale` (ver document/results/scale-*.json).
    override = os.environ.get("RAG_DISTANCE_LIMIT")
    if override:
        return _valid_limit(override)
    if model not in DISTANCE_LIMITS:
        raise UncalibratedModel(
            f"o modelo {model!r} não tem limite do 'não sei' calibrado; rode "
            "`python -m src.cli calibrate` e registre o valor em DISTANCE_LIMITS"
        )
    return DISTANCE_LIMITS[model]


def calibrate(inside: list[float], outside: list[float]) -> tuple[float, float]:
    """Limite = meio do caminho entre a pior pergunta do material e a melhor de fora.

    inside: distância do trecho mais próximo para perguntas que o material responde.
    outside: o mesmo para perguntas fora do material. Devolve (limite, margem).
    """
    worst_inside, best_outside = max(inside), min(outside)
    if worst_inside >= best_outside:
        raise ValueError(
            f"as distâncias se misturam (material até {worst_inside:.3f}, fora a partir de "
            f"{best_outside:.3f}): nenhum limite separa os dois grupos com este modelo"
        )
    return (worst_inside + best_outside) / 2, best_outside - worst_inside


class LocalEmbedder:
    runs_locally = True  # o texto não sai da máquina

    def __init__(self, model: str | None = None, backend=None) -> None:
        self.embed_model = model or os.environ.get("LOCAL_EMBED_MODEL", DEFAULT_LOCAL_MODEL)
        if backend is None:
            # import aqui dentro: os testes passam um backend falso e não baixam o modelo
            from fastembed import TextEmbedding

            backend = TextEmbedding(self.embed_model)  # baixa uma vez e guarda em cache
        self._backend = backend
        # a família e5 foi treinada com prefixos: "passage: " no documento, "query: " na pergunta
        self._e5 = "e5" in self.embed_model.lower()

    def _prefix(self, kind: str, texts: list[str]) -> list[str]:
        return [f"{kind}: {t}" for t in texts] if self._e5 else texts

    def _run(self, texts: list[str]) -> list[list[float]]:
        vectors: Iterable = self._backend.embed(texts, batch_size=16)
        return [[float(x) for x in v] for v in vectors]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return self._run(self._prefix("passage", texts))

    def embed_query(self, text: str) -> list[float]:
        return self._run(self._prefix("query", [text]))[0]


def use_local() -> bool:
    from dotenv import load_dotenv

    load_dotenv()
    return os.environ.get("EMBED_PROVIDER", "local").lower() == "local"


def storage_paths() -> tuple[str, str]:
    """(banco vetorial, registro) do provedor atual: cada modelo no seu arquivo."""
    if use_local():
        return "vectors-local.db", "index_registry-local.db"
    return "vectors.db", "index_registry.db"


def make_embedder():
    """Quem gera os embeddings: o modelo local (padrão) ou a API do Gemini.

    O cliente do Gemini só é criado quando é ele o escolhido: no modo local, o projeto
    roda sem GEMINI_API_KEY.
    """
    if use_local():
        return LocalEmbedder()
    from src.llm_client import GeminiClient

    return GeminiClient()

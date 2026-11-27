"""Dublês de teste compartilhados: LLM falso com embedding de brinquedo."""

import hashlib
import math
import re

DIM = 512
# O embedding de brinquedo dá distâncias maiores que um real; assunto sem nenhuma
# palavra em comum fica acima de 0.9 (colisões de hash); trecho certo fica abaixo de 0.6.
TOY_MAX_DISTANCE = 0.8


def fake_embedding(text: str) -> list[float]:
    """'Embedding' de brinquedo: conta palavras em 512 posições (bag of words com hash).

    Não entende significado como um embedding de verdade, mas textos com as mesmas
    palavras ficam próximos, o que basta para testar o encanamento.
    """
    vec = [0.0] * DIM
    for word in re.findall(r"\w{4,}", text.lower()):
        vec[int(hashlib.md5(word.encode()).hexdigest(), 16) % DIM] += 1.0  # noqa: S324
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


class FakeLLM:
    def __init__(self, embed_model: str = "fake-bow-v1") -> None:
        self.embed_model = embed_model
        self.prompts: list[str] = []
        self.embedded = 0

    def generate(self, prompt: str) -> str:
        self.prompts.append(prompt)
        return "resposta falsa [Art. 1º]"

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        self.embedded += len(texts)  # conta quantos textos foram para a "API"
        return [fake_embedding(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return fake_embedding(text)

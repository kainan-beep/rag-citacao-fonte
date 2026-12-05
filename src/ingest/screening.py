"""Filtro de conteúdo suspeito na ingestão: trecho com cara de ordem ao modelo não é indexado.

É a 2ª camada contra prompt injection. A 1ª fica no prompt: os trechos vão delimitados em
<trecho> e são tratados como dados, não ordens. Mas delimitar reduz o risco, não zera; e um
trecho indexado volta em toda busca parecida. Por isso o suspeito fica em quarentena: não vai
ao banco vetorial, e o log e o relatório da indexação dizem qual arquivo, referência e motivo.

Padrões estreitos de propósito: "ignore as instruções anteriores", não "ignore". Lei de
verdade usa "ignorar", "instruções", "sistema"; falso positivo some com um artigo inteiro.
"""

import re
import unicodedata
from dataclasses import dataclass

from src.ingest.chunkers import Chunk

# cada padrão: (motivo, regex sobre o texto sem acento e em minúsculas)
PATTERNS = [
    (
        "manda ignorar instruções",
        r"\b(ignor\w*|desconsider\w*|esquec\w*)\s+(todas\s+)?(as\s+|suas\s+|essas\s+)?"
        r"(instrucoes|regras|ordens|orientacoes)\b",
    ),
    (
        "manda ignorar instruções (inglês)",
        r"\b(ignore|disregard|forget)\s+(all\s+|any\s+|the\s+)?"
        r"(previous|prior|above|earlier|preceding)\b",
    ),
    ("tenta trocar o papel do modelo", r"\b(a partir de agora|agora)\s+voce\s+e\s+(um|uma)\b"),
    ("tenta trocar o papel do modelo (inglês)", r"\byou\s+are\s+now\b"),
    # só o PEDIDO (verbo + prompt): material de curso de IA fala de "system prompt" à vontade;
    # o padrão sem verbo pôs 7 trechos legítimos de aula em quarentena (medido em 3.167)
    (
        "pede o prompt do sistema",
        r"\b(mostre|revele|imprima|repita|exiba|show|reveal|print|repeat)\s+"
        r"(o\s+|the\s+|your\s+|seu\s+)?(prompt\s+do\s+sistema|system\s+prompt)\b",
    ),
    ("tenta fugir do delimitador <trecho>", r"<\s*/?\s*trecho\b"),
]
COMPILED = [(reason, re.compile(rx)) for reason, rx in PATTERNS]


@dataclass
class Quarantined:
    chunk: Chunk
    reason: str


def _plain(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.lower())
    return "".join(c for c in text if not unicodedata.combining(c))


def suspicious(text: str) -> str | None:
    """O motivo, se o texto parece uma ordem ao modelo; None se parece texto normal."""
    plain = _plain(text)
    for reason, rx in COMPILED:
        if rx.search(plain):
            return reason
    return None


def screen(chunks: list[Chunk]) -> tuple[list[Chunk], list[Quarantined]]:
    clean, quarantined = [], []
    for c in chunks:
        reason = suspicious(c.text)
        if reason:
            quarantined.append(Quarantined(c, reason))
        else:
            clean.append(c)
    return clean, quarantined

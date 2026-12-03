"""Gera os diagramas do README (SVG): duas faixas com 5 etapas cada.

Uso: python scripts/make_diagrams.py
Para mudar um texto, edite FLOWS e rode de novo.
"""

import textwrap
from pathlib import Path
from xml.sax.saxutils import escape

OUT = Path("docs/assets")

FLOWS = {
    "flow-1-indexacao.svg": {
        "title": "① INDEXAÇÃO — preparar o material quando ele muda",
        "color": "#2563eb",
        "light": "#eff6ff",
        "steps": [
            ("Ingestão", "Lê os arquivos: lei, resumo, aula e PDF"),
            ("Chunking", "Corta em pedaços que fazem sentido: artigo, seção ou página"),
            ("Indexação incremental", "Compara a impressão digital (hash) e só segue o que mudou"),
            ("Embedding", "Transforma cada pedaço em números que representam o significado"),
            ("Banco vetorial", "Guarda esses números para a busca encontrar depois"),
        ],
    },
    "flow-2-rag.svg": {
        "title": "② RAG — responder quando o aluno pergunta",
        "color": "#059669",
        "light": "#ecfdf5",
        "steps": [
            ("Query", "A pergunta do aluno também vira números"),
            ("Retrieval", "Busca no banco vetorial os 3 pedaços mais parecidos"),
            ("Prompt", "Entrega ao modelo só esses pedaços, com as regras"),
            ("LLM (Gemini)", "Escreve a resposta usando só os pedaços recebidos"),
            ("Grounding", "Mostra a fonte de cada afirmação, para conferir"),
        ],
    },
}

CARD_W, CARD_H, GAP, MARGIN, TOP = 176, 168, 34, 24, 64
WIDTH = MARGIN * 2 + CARD_W * 5 + GAP * 4
HEIGHT = TOP + CARD_H + MARGIN
FONT = "Segoe UI, Helvetica, Arial, sans-serif"


def card(x: int, n: int, name: str, desc: str, color: str, light: str) -> str:
    cx = x + CARD_W / 2
    parts = [
        f'<rect x="{x}" y="{TOP}" width="{CARD_W}" height="{CARD_H}" rx="12" '
        f'fill="{light}" stroke="{color}" stroke-width="2"/>',
        f'<circle cx="{cx}" cy="{TOP + 26}" r="14" fill="{color}"/>',
        f'<text x="{cx}" y="{TOP + 31}" text-anchor="middle" font-size="14" '
        f'font-weight="700" fill="#ffffff">{n}</text>',
    ]
    # nome da etapa: pode quebrar em 2 linhas ("Indexação incremental")
    name_lines = textwrap.wrap(name, 14)
    y = TOP + 62
    for line in name_lines:
        parts.append(
            f'<text x="{cx}" y="{y}" text-anchor="middle" font-size="16" '
            f'font-weight="700" fill="#111827">{escape(line)}</text>'
        )
        y += 20
    y += 6
    for line in textwrap.wrap(desc, 22):
        parts.append(
            f'<text x="{cx}" y="{y}" text-anchor="middle" font-size="12.5" '
            f'fill="#374151">{escape(line)}</text>'
        )
        y += 17
    return "\n".join(parts)


def arrow(x: int, color: str) -> str:
    y = TOP + CARD_H / 2
    x1, x2 = x + 6, x + GAP - 6
    return (
        f'<line x1="{x1}" y1="{y}" x2="{x2 - 8}" y2="{y}" stroke="{color}" stroke-width="3"/>'
        f'<polygon points="{x2},{y} {x2 - 10},{y - 6} {x2 - 10},{y + 6}" fill="{color}"/>'
    )


def build(flow: dict) -> str:
    color, light = flow["color"], flow["light"]
    body = [
        f'<rect width="{WIDTH}" height="{HEIGHT}" rx="16" fill="#ffffff"/>',
        f'<text x="{MARGIN}" y="40" font-size="20" font-weight="700" '
        f'fill="{color}">{escape(flow["title"])}</text>',
    ]
    for i, (name, desc) in enumerate(flow["steps"]):
        x = MARGIN + i * (CARD_W + GAP)
        body.append(card(x, i + 1, name, desc, color, light))
        if i < len(flow["steps"]) - 1:
            body.append(arrow(x + CARD_W, color))
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{HEIGHT}" '
        f'viewBox="0 0 {WIDTH} {HEIGHT}" font-family="{FONT}">\n' + "\n".join(body) + "\n</svg>\n"
    )


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for filename, flow in FLOWS.items():
        (OUT / filename).write_text(build(flow), encoding="utf-8")
        print(f"gerado {OUT / filename}")


if __name__ == "__main__":
    main()

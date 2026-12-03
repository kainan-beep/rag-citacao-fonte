"""Gera os diagramas do README (SVG): duas faixas com 5 etapas cada.

Cada cartão tem três camadas:
  1. o nome técnico da etapa (em destaque);
  2. o que ela faz, em linguagem simples;
  3. "no projeto": o detalhe concreto (técnica, número real ou arquivo).

Uso: python scripts/make_diagrams.py
Para mudar um texto, edite FLOWS e rode de novo.
"""

import textwrap
from pathlib import Path
from xml.sax.saxutils import escape

OUT = Path("docs/assets")

# (nome técnico, o que faz, [linhas do "no projeto"])
FLOWS = {
    "flow-1-indexacao.svg": {
        "title": "① INDEXAÇÃO — preparar o material quando ele muda",
        "color": "#2563eb",
        "light": "#eff6ff",
        "steps": [
            (
                "Ingestão",
                "Lê os arquivos de cada matéria: lei, resumo, aula e PDF",
                ["nome da pasta = matéria", "PDF lido página a página", "loader.py"],
            ),
            (
                "Chunking",
                "Corta em pedaços que fazem sentido sozinhos",
                [
                    "lei → por artigo",
                    "resumo → por ## seção",
                    "aula → por parágrafo",
                    "PDF → por página",
                ],
            ),
            (
                "Indexação incremental",
                "Compara a impressão digital e só processa o que mudou",
                ["hash SHA-256 + data + modelo", "editei 1 seção:", "1 atualizado, 17 ignorados"],
            ),
            (
                "Embedding",
                "Transforma cada pedaço em números que representam o significado",
                ["gemini-embedding-001", "significado parecido =", "números próximos"],
            ),
            (
                "Banco vetorial",
                "Guarda os números e acha rápido os mais parecidos",
                ["sqlite-vec (arquivo local)", "distância de cosseno", "trocou o Chroma (4 CVEs)"],
            ),
        ],
    },
    "flow-2-rag.svg": {
        "title": "② RAG — responder quando o aluno pergunta",
        "color": "#059669",
        "light": "#ecfdf5",
        "steps": [
            (
                "Query",
                "A pergunta do aluno também vira números",
                ["mesmo modelo dos pedaços", "para poder comparar"],
            ),
            (
                "Retrieval",
                "Busca no banco vetorial os 3 pedaços mais parecidos",
                [
                    "filtro por matéria opcional",
                    "distância > 0,35 →",
                    '"não sei", sem chamar o LLM',
                ],
            ),
            (
                "Prompt",
                "Entrega ao modelo só esses pedaços, com as regras",
                [
                    "responda só com os trechos",
                    "trechos são dados, não ordens",
                    "(contra prompt injection)",
                ],
            ),
            (
                "LLM (Gemini)",
                "Escreve a resposta usando só os pedaços recebidos",
                ["gemini-3.5-flash", "temperatura 0", "retentativa em 429 / 503"],
            ),
            (
                "Grounding",
                "Mostra a fonte da resposta, para conferir",
                ["[Art. 5º — arquivo]", "+ lista de citações", "lei e aula na mesma resposta"],
            ),
        ],
    },
}

CARD_W, CARD_H, GAP, MARGIN, TOP = 212, 300, 30, 24, 64
DETAIL_Y = 186  # onde começa a faixa "no projeto", medido a partir do topo do cartão
WIDTH = MARGIN * 2 + CARD_W * 5 + GAP * 4
HEIGHT = TOP + CARD_H + MARGIN
FONT = "Segoe UI, Helvetica, Arial, sans-serif"


def text(x: float, y: float, s: str, size: float, fill: str, weight: str = "400") -> str:
    return (
        f'<text x="{x}" y="{y}" text-anchor="middle" font-size="{size}" '
        f'font-weight="{weight}" fill="{fill}">{escape(s)}</text>'
    )


def card(x: int, n: int, step: tuple, color: str, light: str) -> str:
    name, desc, details = step
    cx = x + CARD_W / 2
    parts = [
        f'<rect x="{x}" y="{TOP}" width="{CARD_W}" height="{CARD_H}" rx="12" '
        f'fill="{light}" stroke="{color}" stroke-width="2"/>',
        f'<circle cx="{cx}" cy="{TOP + 26}" r="14" fill="{color}"/>',
        text(cx, TOP + 31, str(n), 14, "#ffffff", "700"),
    ]
    # camada 1: nome técnico (pode quebrar em 2 linhas: "Indexação incremental")
    y = TOP + 64
    for line in textwrap.wrap(name, 15):
        parts.append(text(cx, y, line, 17, "#111827", "700"))
        y += 21
    # camada 2: o que faz
    y += 6
    for line in textwrap.wrap(desc, 25):
        parts.append(text(cx, y, line, 13, "#374151"))
        y += 18
    # camada 3: "no projeto", numa faixa branca no rodapé do cartão
    band_y = TOP + DETAIL_Y
    parts += [
        f'<rect x="{x + 8}" y="{band_y}" width="{CARD_W - 16}" height="{CARD_H - DETAIL_Y - 8}" '
        f'rx="8" fill="#ffffff" stroke="{color}" stroke-opacity="0.35"/>',
        text(cx, band_y + 20, "NO PROJETO", 10.5, color, "700"),
    ]
    y = band_y + 40
    for item in details:
        for line in textwrap.wrap(item, 28):
            parts.append(text(cx, y, line, 11.5, "#1f2937"))
            y += 16
    return "\n".join(parts)


def arrow(x: int, color: str) -> str:
    y = TOP + CARD_H / 2
    x1, x2 = x + 5, x + GAP - 5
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
    for i, step in enumerate(flow["steps"]):
        x = MARGIN + i * (CARD_W + GAP)
        body.append(card(x, i + 1, step, color, light))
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

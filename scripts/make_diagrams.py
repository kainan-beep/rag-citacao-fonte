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
                    "lei → por artigo (longo: incisos)",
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


# --- Vantagens da indexação incremental com hash: 4 cartões ---------------------------------

# (título, cor, destaque, legenda do destaque, [pontos])
HASH_BENEFITS = [
    (
        "Economia",
        "#2563eb",
        "0 embeddings",
        "ao reindexar sem mudanças",
        [
            ["editar 1 seção = 1 embedding,", "não 28 (todos os pedaços)"],
            ["o custo acompanha a mudança,", "não o tamanho do acervo"],
        ],
    ),
    (
        "Qualidade das respostas",
        "#059669",
        "segundos",
        "do arquivo salvo à resposta nova",
        [
            ["sem trechos apagados", '("fantasmas") na busca'],
            ["sem vetores de 2 modelos"],
            ["sem duplicatas na busca"],
        ],
    ),
    (
        "Integridade dos dados",
        "#7c3aed",
        "SHA-256",
        "impressão digital de cada pedaço",
        [
            ["falha no meio nunca marca", "texto velho como atualizado"],
            ["rodar 10 vezes = rodar 1 vez"],
            ["reconstrói se o banco sumir"],
        ],
    ),
    (
        "Manutenção",
        "#d97706",
        "log claro",
        "ex.: 1 atualizado, 17 ignorados",
        [
            ["rodar de novo nunca custa caro"],
            ["o monitor indexa ao salvar"],
            ["o registro diz quando e", "com qual modelo indexou"],
        ],
    ),
]


def build_hash_benefits() -> str:
    w, gap, top, card_h = 277, 24, 64, 268
    width = MARGIN * 2 + w * 4 + gap * 3
    height = top + card_h + 80
    body = [
        f'<rect width="{width}" height="{height}" rx="16" fill="#ffffff"/>',
        f'<text x="{MARGIN}" y="40" font-size="20" font-weight="700" fill="#111827">'
        "Por que indexação incremental com hash?</text>",
    ]
    for i, (title, color, big, caption, points) in enumerate(HASH_BENEFITS):
        x = MARGIN + i * (w + gap)
        cx = x + w / 2
        body += [
            f'<rect x="{x}" y="{top}" width="{w}" height="{card_h}" rx="12" fill="#ffffff" '
            f'stroke="{color}" stroke-width="2"/>',
            f'<path d="M{x} {top + 12} a12 12 0 0 1 12 -12 h{w - 24} a12 12 0 0 1 12 12 v34 '
            f'h-{w} z" fill="{color}"/>',
            text(cx, top + 30, title, 16, "#ffffff", "700"),
            text(cx, top + 92, big, 30, color, "800"),
            text(cx, top + 116, caption, 12.5, "#4b5563"),
            f'<line x1="{x + 24}" y1="{top + 136}" x2="{x + w - 24}" y2="{top + 136}" '
            f'stroke="{color}" stroke-opacity="0.3"/>',
        ]
        # cada ponto é uma lista de linhas: "•" na 1ª, continuação recuada e sem marcador
        y = top + 164
        for lines in points:
            for k, line in enumerate(lines):
                lx, label = (x + 22, f"• {line}") if k == 0 else (x + 36, line)
                body.append(
                    f'<text x="{lx}" y="{y}" font-size="13" fill="#1f2937">{escape(label)}</text>'
                )
                y += 19
            y += 7
    # rodapé: de onde vem o "28" do cartão de economia, e o limite do que o hash faz
    body.append(
        text(
            width / 2,
            height - 44,
            "28 pedaços = todo o material de exemplo: 14 da lei (Arts. 1º–4º e 6º + 9 partes do "
            "Art. 5º), 5 seções do resumo, 6 parágrafos da aula e 3 páginas do PDF.",
            12.5,
            "#374151",
        )
    )
    body.append(
        text(
            width / 2,
            height - 22,
            "Limite honesto: o hash detecta mudança; não protege contra quem consegue alterar os "
            "arquivos de data/.",
            12.5,
            "#6b7280",
        )
    )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" font-family="{FONT}">\n' + "\n".join(body) + "\n</svg>\n"
    )


# --- Limitações do RAG: problema → o que o projeto já faz → próximo passo -------------------

RAG_LIMITS = [
    (
        "A busca pode trazer o trecho errado",
        "chunk por estrutura, filtro por matéria e o eval mede se a citação está certa",
        "busca híbrida (palavra-chave + vetor) e reranking",
    ),
    (
        "Só 3 trechos podem não bastar para perguntas amplas",
        "o k é configurável no código e o juiz aponta respostas incompletas",
        "k dinâmico conforme o tipo de pergunta",
    ),
    (
        "Pedaços desiguais: Art. 5º tinha 13.464 caracteres; o menor, 74",
        "artigo > 2.000 caracteres dividido por incisos (com o caput); parágrafo < 150 juntado",
        "medir tokens de cada pedaço; 1 pergunta do Art. 5º ainda falha",
    ),
    (
        "O LLM ainda pode inventar, mesmo com os trechos",
        'prompt "só com os trechos", "não sei" quando nada é parecido, juiz mede fidelidade',
        "conferir notas do juiz à mão e medir a concordância",
    ),
    (
        'Documento malicioso ("ignore as regras")',
        "trechos tratados como dados, delimitados no prompt, com teste",
        "filtro de conteúdo suspeito na ingestão",
    ),
    (
        "Material desatualizado",
        "indexação incremental + monitor de pasta",
        "",
    ),
    (
        "Depende de API externa (cota, sobrecarga)",
        "interface LLMClient, retentativa em 429/503 e Groq como alternativa",
        "embeddings locais, sem depender de cota",
    ),
    (
        'Pergunta que não é de busca ("quantos artigos há?")',
        "",
        "roteador que manda para consulta estruturada (SQL)",
    ),
]


def build_rag_limits() -> str:
    cols = [
        (MARGIN, 360, "Desvantagem do RAG"),
        (MARGIN + 376, 430, "✓ O que o projeto já faz"),
        (MARGIN + 822, 358, "→ Próximo passo"),
    ]
    header_y, row_h, top = 64, 66, 104
    width = MARGIN * 2 + 1180
    height = top + row_h * len(RAG_LIMITS) + 20
    colors = ["#b91c1c", "#047857", "#b45309"]
    fills = ["#fef2f2", "#ecfdf5", "#fffbeb"]
    body = [
        f'<rect width="{width}" height="{height}" rx="16" fill="#ffffff"/>',
        f'<text x="{MARGIN}" y="40" font-size="20" font-weight="700" fill="#111827">'
        "Limitações de um RAG e como o projeto lida com elas</text>",
    ]
    for (x, _w, label), color in zip(cols, colors, strict=True):
        body.append(
            f'<text x="{x + 12}" y="{header_y + 22}" font-size="14" font-weight="700" '
            f'fill="{color}">{escape(label)}</text>'
        )
    for r, row in enumerate(RAG_LIMITS):
        y = top + r * row_h
        for (x, w, _), color, fill, cell in zip(cols, colors, fills, row, strict=True):
            body.append(
                f'<rect x="{x}" y="{y}" width="{w}" height="{row_h - 10}" rx="8" '
                f'fill="{fill if cell else "#f9fafb"}" stroke="{color if cell else "#e5e7eb"}" '
                f'stroke-opacity="0.45"/>'
            )
            lines = textwrap.wrap(cell, int((w - 24) / 7.3)) or ["—"]
            ty = y + (row_h - 10) / 2 - (len(lines) - 1) * 8 + 5
            for line in lines:
                body.append(
                    f'<text x="{x + 12}" y="{ty}" font-size="13" '
                    f'font-weight="{"600" if x == MARGIN else "400"}" '
                    f'fill="{"#111827" if cell else "#9ca3af"}">{escape(line)}</text>'
                )
                ty += 16
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" font-family="{FONT}">\n' + "\n".join(body) + "\n</svg>\n"
    )


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for filename, flow in FLOWS.items():
        (OUT / filename).write_text(build(flow), encoding="utf-8")
        print(f"gerado {OUT / filename}")
    for filename, builder in (
        ("hash-benefits.svg", build_hash_benefits),
        ("rag-limits.svg", build_rag_limits),
    ):
        (OUT / filename).write_text(builder(), encoding="utf-8")
        print(f"gerado {OUT / filename}")


if __name__ == "__main__":
    main()

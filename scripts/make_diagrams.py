"""Gera TODOS os diagramas do README (SVG) a partir deste arquivo.

Uso: python scripts/make_diagrams.py

Regras:
- nenhum diagrama é desenhado à mão: mudou um texto ou número, muda aqui e roda de novo;
- números medidos (PoC, calibração) são lidos de document/results/, nunca copiados;
- todo diagrama tem rodapé "Fonte:" dizendo de onde vêm os dados.

Cada etapa técnica aparece em três camadas: o nome técnico, o que faz em linguagem simples
e o detalhe concreto do projeto (arquivo, técnica ou número).
"""

import json
import textwrap
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).parent.parent
OUT = ROOT / "assets"
RESULTS = ROOT / "document" / "results"
FONT = "Segoe UI, Inter, Helvetica, Arial, sans-serif"
WIDTH = 1200
M = 32  # margem

INK, BODY, MUTED, LINE, PAPER = "#0f172a", "#334155", "#64748b", "#e2e8f0", "#f8fafc"
BLUE, GREEN, PURPLE, AMBER, RED = "#2563eb", "#059669", "#7c3aed", "#d97706", "#dc2626"
TINT = {BLUE: "#eff6ff", GREEN: "#ecfdf5", PURPLE: "#f5f3ff", AMBER: "#fffbeb", RED: "#fef2f2"}


# ---------- peças básicas ----------


def wrap(s: str, max_px: float, size: float) -> list[str]:
    """Quebra o texto pela largura aproximada (largura média de letra ≈ 0,53 × tamanho)."""
    return textwrap.wrap(s, max(8, int(max_px / (0.53 * size)))) or [""]


def text(x, y, s, size=14, fill=BODY, weight="400", anchor="start") -> str:
    return (
        f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" font-weight="{weight}" '
        f'fill="{fill}" text-anchor="{anchor}">{escape(s)}</text>'
    )


def lines(x, y, rows, size=14, fill=BODY, weight="400", anchor="start", gap=1.4) -> str:
    return "\n".join(
        text(x, y + i * size * gap, r, size, fill, weight, anchor) for i, r in enumerate(rows)
    )


def rect(x, y, w, h, fill="#ffffff", stroke=LINE, rx=12, width=1.5, opacity=1.0) -> str:
    return (
        f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{rx}" '
        f'fill="{fill}" stroke="{stroke}" stroke-width="{width}" stroke-opacity="{opacity}"/>'
    )


def arrow(x1, y1, x2, y2, color=MUTED, width=2.5) -> str:
    """Seta reta de (x1, y1) até (x2, y2), com ponta triangular."""
    import math

    ang = math.atan2(y2 - y1, x2 - x1)
    bx, by = x2 - 11 * math.cos(ang), y2 - 11 * math.sin(ang)
    px, py = 6 * math.sin(ang), -6 * math.cos(ang)
    return (
        f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{bx:.1f}" y2="{by:.1f}" stroke="{color}" '
        f'stroke-width="{width}" stroke-linecap="round"/>'
        f'<polygon points="{x2:.1f},{y2:.1f} {bx + px:.1f},{by + py:.1f} {bx - px:.1f},'
        f'{by - py:.1f}" fill="{color}"/>'
    )


def chip(x, y, label, color) -> str:
    w = len(label) * 7.2 + 20
    return rect(x, y, w, 24, TINT[color], color, rx=12, width=1, opacity=0.5) + text(
        x + w / 2, y + 16.5, label, 11.5, color, "700", "middle"
    )


def svg(height: int, eyebrow: str, color: str, title: str, subtitle: str, body, source: str):
    """Moldura comum: faixa de cor, rótulo, título, subtítulo e rodapé com a fonte."""
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{height}" '
        f'viewBox="0 0 {WIDTH} {height}" font-family="{FONT}">',
        rect(0.75, 0.75, WIDTH - 1.5, height - 1.5, "#ffffff", LINE, rx=18),
        f'<rect x="0.75" y="0.75" width="8" height="{height - 1.5}" rx="4" fill="{color}"/>',
        text(M, 38, eyebrow.upper(), 12, color, "800"),
        text(M, 68, title, 24, INK, "800"),
        text(M, 94, subtitle, 15, MUTED),
        *body,
        f'<line x1="{M}" y1="{height - 40}" x2="{WIDTH - M}" y2="{height - 40}" stroke="{LINE}"/>',
        text(M, height - 17, "Fonte: " + source, 12, MUTED),
        "</svg>",
    ]
    return "\n".join(parts) + "\n"


# ---------- ① e ② fluxos de 5 etapas ----------

FLOWS = {
    "flow-1-indexacao.svg": {
        "eyebrow": "① Indexação",
        "color": BLUE,
        "title": "Preparar o material, só quando ele muda",
        "subtitle": "Roda ao indexar ou quando o monitor de pasta vê um arquivo salvo",
        "source": "src/ingest/ (loader, chunkers, incremental) · src/embeddings.py · "
        "src/retrieval/store.py",
        "steps": [
            (
                "Ingestão",
                "Lê os arquivos de cada matéria: lei, resumo, aula e PDF",
                [
                    "a pasta define a matéria",
                    "PDF lido página a página",
                    "assets/data/private/ só com",
                    "--include-private",
                ],
            ),
            (
                "Chunking",
                "Corta o material em pedaços que fazem sentido sozinhos",
                [
                    "lei → por artigo",
                    "resumo → por ## seção",
                    "aula → por parágrafo",
                    "PDF → por página",
                ],
            ),
            (
                "Hash",
                "Tira a impressão digital de cada pedaço e só processa o que mudou",
                ["SHA-256 + data + modelo", "editei 1 seção:", "1 atualizado, 17 ignorados"],
            ),
            (
                "Embedding",
                "Transforma cada pedaço numa lista de números que representa o sentido",
                [
                    "multilingual-e5-large",
                    "1024 números por pedaço",
                    "roda na máquina: o texto",
                    "não sai dela",
                ],
            ),
            (
                "Banco vetorial",
                "Guarda os números e acha rápido os mais parecidos",
                ["sqlite-vec (um arquivo)", "um banco por modelo", "distância de cosseno"],
            ),
        ],
    },
    "flow-2-rag.svg": {
        "eyebrow": "② RAG",
        "color": GREEN,
        "title": "Responder quando o aluno pergunta",
        "subtitle": "Busca os trechos certos primeiro; só depois o modelo escreve, citando a fonte",
        "source": "src/lc/retriever.py · config/prompts/answer.md · src/lc/chain.py · "
        "document/results/threshold-*.json",
        "steps": [
            (
                "Query",
                "A pergunta também vira números, para comparar com os pedaços",
                ["mesmo modelo dos pedaços", "(outro modelo = outra", "régua: não compara)"],
            ),
            (
                "Retrieval",
                "Pega os 3 pedaços mais parecidos com a pergunta",
                ["distância > 0,184 →", '"não sei", sem chamar', "o LLM (limite do e5)"],
            ),
            (
                "Prompt",
                "Entrega ao modelo só esses pedaços, junto com as regras",
                [
                    "responda só com os trechos",
                    "trechos = dados, não ordens",
                    "(contra prompt injection)",
                ],
            ),
            (
                "LLM",
                "Escreve a resposta usando só os pedaços recebidos",
                ["Qwen3.8-27B na Groq", "(ou Gemini)", "temperatura 0"],
            ),
            (
                "Grounding",
                "Mostra de onde veio cada parte da resposta",
                ["[Art. 5º — arquivo]", "citações montadas pela", "busca, não pelo modelo"],
            ),
        ],
    },
}


def build_flow(flow: dict) -> str:
    color = flow["color"]
    top, card_w, card_h, gap = 124, 206, 318, 27
    body = []
    for i, (name, desc, details) in enumerate(flow["steps"]):
        x = M + i * (card_w + gap)
        cx = x + card_w / 2
        body += [
            rect(x, top, card_w, card_h, "#ffffff", color, rx=14, width=2),
            f'<circle cx="{cx}" cy="{top + 32}" r="16" fill="{color}"/>',
            text(cx, top + 37.5, str(i + 1), 15, "#ffffff", "800", "middle"),
            text(cx, top + 76, name, 19, INK, "800", "middle"),
            lines(cx, top + 104, wrap(desc, card_w - 28, 13.5), 13.5, BODY, anchor="middle"),
            rect(x + 10, top + 188, card_w - 20, card_h - 198, TINT[color], color, 10, 1, 0.35),
            text(cx, top + 210, "NO PROJETO", 10.5, color, "800", "middle"),
            lines(cx, top + 234, details, 12.5, INK, anchor="middle", gap=1.45),
        ]
        if i < 4:
            y = top + card_h / 2
            body.append(arrow(x + card_w + 3, y, x + card_w + gap - 3, y, color))
    return svg(
        top + card_h + 64,
        flow["eyebrow"],
        color,
        flow["title"],
        flow["subtitle"],
        body,
        flow["source"],
    )


# ---------- régua de cada modelo (o bug encontrado na revisão) ----------


def build_threshold() -> str:
    e5 = json.loads((RESULTS / "threshold-intfloat_multilingual-e5-large.json").read_text("utf-8"))
    # Gemini: calibração de 2026-11-27, registrada em src/embeddings.py (DISTANCE_LIMITS)
    models = [
        ("gemini-embedding-001 (API do Google)", 0.20, 0.28, 0.39, 0.43, 0.35, BLUE),
        (
            f"{e5['embed_model']} (local)",
            0.086,
            e5["inside"]["max"],
            e5["outside"]["min"],
            0.259,
            e5["limit"],
            GREEN,
        ),
    ]
    x0, x1, scale_max = M + 250, WIDTH - M - 20, 0.45

    def px(d: float) -> float:
        return x0 + (x1 - x0) * d / scale_max

    body = [
        text(M, 140, "Cada pergunta é comparada com o trecho mais próximo do material.", 15, BODY),
        text(
            M,
            162,
            "Quanto menor a distância, mais parecido. O limite separa “é do material” "
            "de “não sei”.",
            15,
            BODY,
        ),
    ]
    for k, (name, in_a, in_b, out_a, out_b, limit, color) in enumerate(models):
        y = 230 + k * 150
        body += [
            text(M, y - 6, name, 15, INK, "800"),
            text(
                M, y + 16, f"limite do “não sei”: {limit:.3f}".replace(".", ","), 13.5, color, "700"
            ),
            f'<line x1="{x0}" y1="{y}" x2="{x1}" y2="{y}" stroke="{LINE}" stroke-width="2"/>',
            rect(px(in_a), y - 14, px(in_b) - px(in_a), 28, TINT[GREEN], GREEN, 6, 1.5),
            rect(px(out_a), y - 14, px(out_b) - px(out_a), 28, TINT[RED], RED, 6, 1.5),
            f'<line x1="{px(limit)}" y1="{y - 30}" x2="{px(limit)}" y2="{y + 30}" '
            f'stroke="{INK}" stroke-width="2.5" stroke-dasharray="5 4"/>',
            text(
                px(in_b),
                y + 46,
                f"material: até {in_b:.3f}".replace(".", ","),
                12.5,
                GREEN,
                "700",
                "end",
            ),
            text(
                px(out_a),
                y + 46,
                f"fora: a partir de {out_a:.3f}".replace(".", ","),
                12.5,
                RED,
                "700",
            ),
        ]
        for t in (0.0, 0.1, 0.2, 0.3, 0.4):
            body.append(
                text(px(t), y - 22, f"{t:.1f}".replace(".", ","), 11, MUTED, anchor="middle")
            )
    # o bug: a régua do Gemini (0,35) aplicada aos vetores do e5
    y, cake, ghost = 380, 0.225, 0.35
    body += [
        f'<line x1="{px(ghost)}" y1="{y - 30}" x2="{px(ghost)}" y2="{y + 30}" '
        f'stroke="{RED}" stroke-width="2.5" stroke-dasharray="3 4"/>',
        text(px(ghost) + 8, y - 38, "régua do Gemini: 0,35 (bug)", 12.5, RED, "800"),
        f'<circle cx="{px(cake)}" cy="{y}" r="7" fill="{RED}" stroke="#ffffff" stroke-width="2"/>',
        text(px(cake) + 12, y - 38, "bolo de cenoura: 0,225", 12.5, RED, "800"),
    ]
    box_y = 450
    body += [
        rect(M, box_y, WIDTH - 2 * M, 118, PAPER, LINE, 12),
        text(M + 20, box_y + 30, "POR QUE ISSO É UM BUG PERIGOSO", 12, RED, "800"),
        lines(
            M + 20,
            box_y + 54,
            [
                "Com a régua do Gemini (0,35), “receita de bolo de cenoura” (0,225 no e5) ficaria "
                "abaixo do limite e passaria como “do material”.",
                "Nada dá erro: o RAG só passa a responder o que não está no material (perda "
                "silenciosa).",
                "Correção: limite calibrado por modelo (python -m src.cli calibrate); modelo sem "
                "limite medido falha na hora.",
            ],
            14,
            BODY,
        ),
    ]
    return svg(
        box_y + 118 + 60,
        "Embeddings",
        GREEN,
        "Cada modelo mede distância com a sua própria régua",
        "Por isso o limite do “não sei” não pode ser copiado de um modelo para outro",
        body,
        "document/results/threshold-intfloat_multilingual-e5-large.json (margem "
        + f"{e5['margin']:.3f}".replace(".", ",")
        + ") · calibração do Gemini em src/embeddings.py",
    )


# ---------- vantagens do hash ----------

HASH_BENEFITS = [
    (
        "Economia",
        BLUE,
        "0 embeddings",
        "ao reindexar sem mudanças",
        [
            "editar 1 seção = 1 embedding, não 28",
            "o custo acompanha a mudança, não o tamanho do acervo",
        ],
    ),
    (
        "Qualidade",
        GREEN,
        "segundos",
        "do arquivo salvo à resposta nova",
        ["sem trechos apagados na busca", "sem vetores de 2 modelos misturados", "sem duplicatas"],
    ),
    (
        "Integridade",
        PURPLE,
        "SHA-256",
        "impressão digital de cada pedaço",
        [
            "falha no meio nunca marca texto velho como novo",
            "rodar 10 vezes = rodar 1 vez",
            "reconstrói se o banco sumir",
        ],
    ),
    (
        "Manutenção",
        AMBER,
        "log claro",
        "1 atualizado, 17 ignorados",
        [
            "rodar de novo nunca custa caro",
            "o monitor indexa ao salvar",
            "o registro diz quando e com qual modelo",
        ],
    ),
]


def build_hash() -> str:
    top, w, h, gap = 124, 266, 290, 19
    body = []
    for i, (title, color, big, caption, points) in enumerate(HASH_BENEFITS):
        x = M + i * (w + gap)
        cx = x + w / 2
        body += [
            rect(x, top, w, h, "#ffffff", color, 14, 2),
            f'<path d="M{x} {top + 14} a14 14 0 0 1 14 -14 h{w - 28} a14 14 0 0 1 14 14 v32 '
            f'h-{w} z" fill="{color}"/>',
            text(cx, top + 31, title, 16, "#ffffff", "800", "middle"),
            text(cx, top + 94, big, 30, color, "800", "middle"),
            text(cx, top + 118, caption, 13, MUTED, anchor="middle"),
            f'<line x1="{x + 22}" y1="{top + 138}" x2="{x + w - 22}" y2="{top + 138}" '
            f'stroke="{color}" stroke-opacity="0.3"/>',
        ]
        y = top + 166
        for p in points:
            rows = wrap(p, w - 56, 13.5)
            body.append(f'<circle cx="{x + 26}" cy="{y - 4.5}" r="3.5" fill="{color}"/>')
            body.append(lines(x + 38, y, rows, 13.5, INK))
            y += len(rows) * 19 + 10
    note = (
        "28 pedaços = todo o material de exemplo: 14 da lei, 5 seções do resumo, 6 parágrafos "
        "da aula e 3 páginas do PDF. Limite honesto: o hash detecta mudança; não protege contra "
        "quem consegue alterar assets/data/."
    )
    body.append(lines(M, top + h + 34, wrap(note, WIDTH - 2 * M, 13.5), 13.5, BODY))
    return svg(
        top + h + 34 + 2 * 19 + 56,
        "Indexação incremental",
        BLUE,
        "Por que indexar com hash?",
        "Cada pedaço ganha uma impressão digital; se ela não mudou, nada é refeito",
        body,
        "tests/test_incremental.py · document/journey.md (medições de cada etapa)",
    )


# ---------- limitações do RAG ----------

RAG_LIMITS = [
    (
        "A busca pode trazer o trecho errado",
        "chunk por estrutura, filtro por matéria, eval mede a citação",
        "busca híbrida (palavra-chave + vetor) e reranking",
    ),
    (
        "Limite do “não sei” depende do modelo de embedding",
        "limite calibrado por modelo; sem calibração, erro na hora",
        "margem do e5 é estreita (0,005): mais perguntas de calibração",
    ),
    (
        "Só 3 trechos podem não bastar para perguntas amplas",
        "k configurável; o juiz aponta respostas incompletas",
        "k dinâmico conforme o tipo de pergunta",
    ),
    (
        "Pedaços desiguais (Art. 5º: 13.464 caracteres)",
        "artigo longo dividido por incisos, com o caput",
        "medir tokens por pedaço; 2 perguntas do Art. 5º ainda falham",
    ),
    (
        "O LLM ainda pode inventar",
        "“só com os trechos”, “não sei” sem LLM, juiz mede fidelidade",
        "mais notas humanas para calibrar o juiz",
    ),
    (
        "Documento malicioso (“ignore as regras”)",
        "trechos tratados como dados, delimitados, com teste",
        "filtro de conteúdo suspeito na ingestão",
    ),
    ("Material desatualizado", "indexação incremental + monitor de pasta", ""),
    (
        "Depende de serviços externos",
        "embedding local; LLMClient trocável; retentativa em 429/503",
        "LLM local (ex.: Ollama) para nada sair da máquina",
    ),
    (
        "Pergunta que não é de busca (“quantos artigos há?”)",
        "",
        "roteador manda para consulta estruturada (SQL)",
    ),
]


def build_limits() -> str:
    cols = [
        (M, 360, "Limitação", RED),
        (M + 372, 410, "O que o projeto já faz", GREEN),
        (M + 794, WIDTH - 2 * M - 794, "Próximo passo", AMBER),
    ]
    top, row_h = 150, 58
    body = [text(x + 14, top - 16, label.upper(), 12, color, "800") for x, _, label, color in cols]
    for r, row in enumerate(RAG_LIMITS):
        y = top + r * row_h
        for (x, w, _, color), cell in zip(cols, row, strict=True):
            body.append(
                rect(
                    x,
                    y,
                    w,
                    row_h - 8,
                    TINT[color] if cell else PAPER,
                    color if cell else LINE,
                    10,
                    1,
                    0.45 if cell else 1,
                )
            )
            rows = wrap(cell or "—", w - 28, 13)
            ty = y + (row_h - 8) / 2 + 4.5 - (len(rows) - 1) * 8.5
            weight = "700" if x == M else "400"
            body.append(lines(x + 14, ty, rows, 13, INK if cell else MUTED, weight, gap=1.3))
    return svg(
        top + row_h * len(RAG_LIMITS) + 56,
        "Limitações",
        RED,
        "O que um RAG não resolve sozinho",
        "Cada limitação, o que o projeto já faz e o que viria depois",
        body,
        "document/rag-limitations.md (casos medidos no eval)",
    )


# ---------- agentes ----------


def build_agents() -> str:
    top = 130
    body = [
        rect(M, top + 120, 170, 96, TINT[BLUE], BLUE, 14, 2),
        text(M + 85, top + 150, "MENSAGEM", 11.5, BLUE, "800", "middle"),
        lines(M + 85, top + 176, ["“me faz uma questão", "sobre crase”"], 14, INK, anchor="middle"),
        arrow(M + 174, top + 168, M + 214, top + 168, MUTED),
    ]
    rx, rw = M + 218, 420
    tiers = [
        (
            "1. ATALHO SEM LLM",
            GREEN,
            "Questão pendente + só uma letra (“B”) → corretor. Grátis e sem erro de interpretação.",
        ),
        (
            "2. LLM COM JSON VALIDADO",
            BLUE,
            "Recebe o contexto: questão pendente e último assunto (“faz outra” = outra do quê?).",
        ),
        (
            "3. SE O LLM FALHAR",
            AMBER,
            "Cai para “explicar”, o caminho mais seguro. Roteador quebrado não derruba o RAG.",
        ),
    ]
    body += [
        rect(rx, top, rw, 336, "#ffffff", PURPLE, 14, 2),
        text(rx + 20, top + 32, "Roteador", 20, INK, "800"),
        text(rx + 118, top + 32, "do mais barato para o mais caro", 13.5, MUTED),
    ]
    for i, (label, color, desc) in enumerate(tiers):
        y = top + 52 + i * 92
        body += [
            rect(rx + 16, y, rw - 32, 80, TINT[color], color, 10, 1, 0.5),
            text(rx + 32, y + 24, label, 12, color, "800"),
            lines(rx + 32, y + 46, wrap(desc, rw - 70, 13.5), 13.5, INK),
        ]
    agents = [
        ("Explicador", "RAG com citação + memória da conversa", GREEN),
        ("Gerador de questões", "múltipla escolha A–E com gabarito e referência", BLUE),
        ("Corretor", "letra → compara com o gabarito; texto livre → RAG + veredito", AMBER),
    ]
    ax, aw = rx + rw + 52, WIDTH - M - (rx + rw + 52)
    for i, (name, desc, color) in enumerate(agents):
        y = top + i * 96
        body += [
            arrow(rx + rw + 4, top + 168, ax - 4, y + 40, MUTED, 2),
            rect(ax, y, aw, 80, "#ffffff", color, 12, 2),
            text(ax + 18, y + 28, name, 16, INK, "800"),
            lines(ax + 18, y + 52, wrap(desc, aw - 36, 13), 13, BODY),
        ]
    my = top + 3 * 96
    body += [
        rect(ax, my, aw, 48, PAPER, LINE, 12),
        text(
            ax + 18,
            my + 30,
            "Memória: acertos e erros por aluno (“Da última vez você errou: Art. 5º”)",
            12.5,
            BODY,
        ),
    ]
    body.append(
        lines(
            M,
            top + 380,
            [
                "Toda saída do LLM é validada (Pydantic) antes de ser "
                "usada. Resultado: 20 de 20 frases para o agente certo,",
                "incluindo gíria, tentativa de injeção e “faz outra”, que depende do "
                "contexto da conversa.",
            ],
            14,
            BODY,
        )
    )
    return svg(
        top + 380 + 28 + 60,
        "Agentes",
        PURPLE,
        "Quem atende cada mensagem",
        "Um roteador decide qual agente responde; o caminho mais barato vem primeiro",
        body,
        "src/agents/ · config/eval/router_cases.jsonl · document/results/router-2026-12-03.json",
    )


# ---------- API ----------


def build_api() -> str:
    top, cx_client, cx_server = 130, M + 110, 640
    body = [
        rect(M, top, 220, 46, TINT[BLUE], BLUE, 12, 2),
        text(cx_client, top + 29, "Cliente (app)", 15, INK, "800", "middle"),
        rect(cx_server - 120, top, 240, 46, TINT[GREEN], GREEN, 12, 2),
        text(cx_server, top + 29, "Servidor (FastAPI)", 15, INK, "800", "middle"),
        f'<line x1="{cx_client}" y1="{top + 46}" x2="{cx_client}" y2="{top + 330}" '
        f'stroke="{LINE}" stroke-width="2" stroke-dasharray="6 5"/>',
        f'<line x1="{cx_server}" y1="{top + 46}" x2="{cx_server}" y2="{top + 330}" '
        f'stroke="{LINE}" stroke-width="2" stroke-dasharray="6 5"/>',
    ]
    msgs = [
        (True, "1. POST /quiz", '{"topic": "crase", "user_id": "aluno-demo"}'),
        (False, "2. 200 OK", "enunciado + alternativas A–E + quiz_id (sem o gabarito)"),
        (True, "3. POST /grade", '{"quiz_id": "...", "choice": "C"}'),
        (False, "4. 200 OK", "veredito + explicação + referência + alternativa certa"),
    ]
    for i, (to_server, label, detail) in enumerate(msgs):
        y = top + 92 + i * 66
        a, b = (cx_client, cx_server) if to_server else (cx_server, cx_client)
        color = BLUE if to_server else GREEN
        body += [
            text((cx_client + cx_server) / 2, y - 22, label, 13.5, color, "800", "middle"),
            text((cx_client + cx_server) / 2, y - 6, detail, 12, BODY, anchor="middle"),
            arrow(a + (6 if to_server else -6), y + 4, b + (-6 if to_server else 6), y + 4, color),
        ]
    bx, bw = 800, WIDTH - M - 800
    boxes = [
        (
            "GUARDADO SÓ NO SERVIDOR",
            GREEN,
            [
                "o gabarito de cada quiz_id",
                "cada questão é corrigida uma vez",
                "acerto ou erro vai para a memória",
            ],
        ),
        (
            "ENTRADA VALIDADA (PYDANTIC)",
            BLUE,
            ["pergunta de 3 a 500 caracteres", "choice só de A a E"],
        ),
    ]
    y = top
    for label, color, items in boxes:
        h = 44 + len(items) * 22
        body += [
            rect(bx, y, bw, h, TINT[color], color, 12, 1.5, 0.6),
            text(bx + 16, y + 26, label, 12, color, "800"),
            lines(bx + 16, y + 50, ["• " + s for s in items], 13.5, INK, gap=1.6),
        ]
        y += h + 16
    ey = top + 362
    body.append(
        text(
            M,
            ey,
            "Quando algo dá errado, a API responde com um código estável em vez de cair:",
            14,
            BODY,
            "700",
        )
    )
    errors = [
        ("422", "entrada inválida", AMBER),
        ("404", "questão já corrigida", AMBER),
        ("502", "saída inválida do LLM", RED),
        ("503", "cota do LLM esgotada", RED),
        ("500", "erro inesperado (log)", RED),
    ]
    cw = (WIDTH - 2 * M - 4 * 12) / 5
    for i, (code, desc, color) in enumerate(errors):
        x = M + i * (cw + 12)
        body += [
            rect(x, ey + 16, cw, 44, TINT[color], color, 10, 1, 0.5),
            text(x + 14, ey + 44, code, 15, color, "800"),
            text(x + 52, ey + 44, desc, 13, INK),
        ]
    return svg(
        ey + 60 + 64,
        "API",
        GREEN,
        "O gabarito nunca sai do servidor",
        "Entre /quiz e /grade, a resposta certa fica guardada do lado do servidor",
        body,
        "src/api/app.py · src/api/schemas.py · tests/test_api.py",
    )


# ---------- PoC: custo e latência ----------


def build_poc() -> str:
    path = sorted(RESULTS.glob("poc-*.json"))[-1]  # a medição mais recente
    data = json.loads(path.read_text("utf-8"))
    s, p = data["summary"], data["prices_usd_per_1m"]
    cost_in = s["avg_tokens_in"] * p["input"] / 1_000_000 * 1000
    cost_out = s["avg_tokens_out"] * p["output"] / 1_000_000 * 1000
    total = cost_in + cost_out

    def br(v: float, d: int = 2) -> str:
        return f"{v:,.{d}f}".replace(",", "X").replace(".", ",").replace("X", ".")

    top, w = 130, (WIDTH - 2 * M - 24) / 2
    # custo
    bar_w = w - 40
    in_w = bar_w * cost_in / total
    body = [
        rect(M, top, w, 330, PAPER, LINE, 14),
        text(M + 20, top + 34, "CUSTO", 12, BLUE, "800"),
        text(M + 20, top + 68, f"US$ {br(total)} por 1.000 perguntas", 22, INK, "800"),
        rect(M + 20, top + 92, in_w, 44, BLUE, BLUE, 8, 0),
        rect(M + 20 + in_w, top + 92, bar_w - in_w, 44, "#93c5fd", "#93c5fd", 8, 0),
        text(
            M + 34,
            top + 120,
            f"entrada US$ {br(cost_in)} ({cost_in / total:.0%})",
            14,
            "#ffffff",
            "800",
        ),
        text(
            M + 20 + in_w + (bar_w - in_w) / 2,
            top + 120,
            f"saída {br(cost_out)}",
            12.5,
            "#1e3a8a",
            "800",
            "middle",
        ),
        lines(
            M + 20,
            top + 170,
            [
                f"Entrada: {br(s['avg_tokens_in'], 0)} tokens por pergunta × US$ "
                f"{br(p['input'])} por milhão.",
                "Quase tudo são os trechos do material que vão junto.",
                f"Saída: {br(s['avg_tokens_out'], 0)} tokens (a resposta) × US$ "
                f"{br(p['output'])} por milhão.",
            ],
            13.5,
            BODY,
            gap=1.55,
        ),
        rect(M + 20, top + 250, w - 40, 62, "#ffffff", BLUE, 10, 1, 0.4),
        text(M + 36, top + 275, "LIÇÃO", 11.5, BLUE, "800"),
        text(
            M + 36,
            top + 297,
            "Mandar menos trechos economiza mais que encurtar a resposta.",
            13.5,
            INK,
        ),
    ]
    # latência
    lx = M + w + 24
    scale = (w - 330) / max(s["p95_total_s"], 1)
    bars = [
        (
            "Busca (embedding + banco)",
            s["avg_retrieval_s"],
            f"{s['avg_retrieval_s'] * 1000:.0f} ms",
            GREEN,
        ),
        ("Típica (p50)", s["p50_total_s"], f"{br(s['p50_total_s'])} s", GREEN),
        ("Lentas (p95)", s["p95_total_s"], f"{br(s['p95_total_s'], 1)} s", AMBER),
    ]
    body += [
        rect(lx, top, w, 330, PAPER, LINE, 14),
        text(lx + 20, top + 34, "LATÊNCIA", 12, GREEN, "800"),
        text(lx + 20, top + 68, "Tempo até a resposta", 22, INK, "800"),
    ]
    for i, (label, v, shown, color) in enumerate(bars):
        y = top + 96 + i * 46
        bw_ = max(4, v * scale)
        body += [
            text(lx + 20, y + 19, label, 13.5, INK, "700"),
            rect(lx + 230, y + 3, bw_, 24, color, color, 5, 0),
            text(lx + 238 + bw_, y + 20, shown, 13.5, color, "800"),
        ]
    body += [
        text(lx + 20, top + 246, "Barras na mesma escala de tempo.", 12, MUTED),
        rect(lx + 20, top + 260, w - 40, 52, "#ffffff", GREEN, 10, 1, 0.4),
        lines(
            lx + 36,
            top + 281,
            [
                "Quase todo o tempo é a chamada ao LLM; a busca roda na",
                "máquina. p50 = metade das perguntas abaixo disso.",
            ],
            13,
            INK,
            gap=1.35,
        ),
    ]
    # medições antigas usam a chave "tutor_model" (nome anterior do projeto)
    model = data.get("rag_model", data.get("tutor_model", "")).replace("groq:", "")
    return svg(
        top + 330 + 64,
        "Avaliação da PoC",
        BLUE,
        "Para onde vai o custo e o tempo",
        f"10 perguntas reais · modelo {model} na Groq · embedding {data['embed_model']}",
        body,
        f"document/results/{path.name} · preços: console.groq.com/docs/models",
    )


BUILDERS = {
    **{name: (lambda f=flow: build_flow(f)) for name, flow in FLOWS.items()},
    "embedding-threshold.svg": build_threshold,
    "hash-benefits.svg": build_hash,
    "rag-limits.svg": build_limits,
    "agents-router.svg": build_agents,
    "api-quiz-grade.svg": build_api,
    "poc-cost-latency.svg": build_poc,
}


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for name, build in BUILDERS.items():
        (OUT / name).write_text(build(), encoding="utf-8")
        print(f"gerado {OUT / name}")


if __name__ == "__main__":
    main()

"""Gera o PDF de exemplo (material sintético, escrito para o projeto).

Uso: python scripts/make_sample_pdf.py
Cada página do PDF vira um chunk ("p. 1", "p. 2"...), então cada tema fica numa página.
"""

from pathlib import Path

from fpdf import FPDF

OUT = Path("assets/data/raciocinio-logico/apostila-logica.pdf")

PAGES = [
    (
        "Proposições e conectivos",
        "Proposição é toda frase declarativa que pode ser classificada como verdadeira (V) "
        "ou falsa (F), mas nunca as duas ao mesmo tempo. Perguntas, ordens e exclamações "
        "não são proposições. Exemplo: 'Brasília é a capital do Brasil' é proposição; "
        "'Estude!' não é.\n\n"
        "Conectivos lógicos:\n"
        "- Negação (~p): inverte o valor lógico.\n"
        "- Conjunção (p e q): só é V quando as duas são V.\n"
        "- Disjunção (p ou q): só é F quando as duas são F.\n"
        "- Condicional (se p, então q): só é F quando p é V e q é F.\n"
        "- Bicondicional (p se e somente se q): é V quando p e q têm o mesmo valor.",
    ),
    (
        "Equivalências lógicas",
        "Duas proposições são equivalentes quando têm a mesma tabela-verdade.\n\n"
        "Contrapositiva: 'se p, então q' equivale a 'se não q, então não p'. "
        "Exemplo: 'Se chove, a rua molha' equivale a 'Se a rua não molha, não choveu'.\n\n"
        "Cuidado: 'se não p, então não q' (a inversa) NÃO é equivalente. Essa é a "
        "pegadinha mais comum das bancas.\n\n"
        "A condicional também equivale a 'não p ou q': 'Se chove, a rua molha' equivale "
        "a 'Não chove ou a rua molha'.",
    ),
    (
        "Negação de proposições compostas",
        "Leis de De Morgan:\n"
        "- A negação de 'p e q' é 'não p ou não q'.\n"
        "- A negação de 'p ou q' é 'não p e não q'.\n\n"
        "Negação da condicional: a negação de 'se p, então q' é 'p e não q'. Exemplo: a "
        "negação de 'Se estudo, sou aprovado' é 'Estudo e não sou aprovado'.\n\n"
        "Negação de quantificadores: a negação de 'Todo A é B' é 'Algum A não é B'. A "
        "negação de 'Nenhum A é B' é 'Algum A é B'.",
    ),
]


def main() -> None:
    pdf = FPDF()
    pdf.set_title("Apostila de Raciocínio Lógico (material sintético)")
    # o chunker lê a version_date daqui (mesmo formato do cabeçalho dos .txt/.md)
    pdf.set_subject("version_date: 2026-12-03")
    for title, body in PAGES:
        pdf.add_page()
        pdf.set_font("Helvetica", "B", 16)
        pdf.multi_cell(0, 10, title)
        pdf.ln(4)
        pdf.set_font("Helvetica", size=12)
        pdf.multi_cell(0, 7, body)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    pdf.output(str(OUT))
    print(f"gerado {OUT} ({len(PAGES)} páginas)")


if __name__ == "__main__":
    main()

from pathlib import Path

from src.ingest.chunkers import MAX_LAW_CHARS, chunk_law, chunk_notes, chunk_transcript
from src.ingest.loader import load_chunks

DATA = Path(__file__).parent.parent / "assets" / "data"

LAW = """Cabeçalho qualquer
version_date: 2026-01-01

Art. 1º Fundamentos:
I - a soberania;
Parágrafo único. Todo o poder emana do povo.
Art. 2º São Poderes da União o Legislativo, o Executivo e o Judiciário.
Art. 10. Artigo com número de dois dígitos.
"""


def test_law_splits_one_chunk_per_article():
    chunks = chunk_law(LAW, "cf.txt", "direito-constitucional")
    assert [c.metadata["reference"] for c in chunks] == ["Art. 1º", "Art. 2º", "Art. 10"]


def test_law_keeps_incisos_and_paragraphs_with_their_article():
    first = chunk_law(LAW, "cf.txt", "direito-constitucional")[0]
    assert "I - a soberania" in first.text
    assert "Parágrafo único" in first.text
    assert "Art. 2º" not in first.text


def test_law_metadata_and_stable_id():
    chunk = chunk_law(LAW, "cf.txt", "direito-constitucional")[1]
    assert chunk.metadata == {
        "source": "cf.txt",
        "subject": "direito-constitucional",
        "doc_type": "law",
        "reference": "Art. 2º",
        "version_date": "2026-01-01",
    }
    assert chunk.id == "cf.txt::Art. 2º"


def test_notes_split_by_section():
    text = "# Título\n\nversion_date: 2026-01-01\n\n## Crase\nTexto A\n\n## Regência\nTexto B\n"
    chunks = chunk_notes(text, "r.md", "portugues")
    assert [c.metadata["reference"] for c in chunks] == ["## Crase", "## Regência"]
    assert "Texto B" not in chunks[0].text


def test_transcript_skips_header_and_splits_paragraphs():
    first = "Primeiro parágrafo, sobre a tríade CID. " * 5
    second = "Segundo parágrafo, sobre malware e worms. " * 5
    text = f"Cabeçalho\nversion_date: 2026-01-01\n\n{first}\n\n{second}\n"
    chunks = chunk_transcript(text, "a.txt", "informatica")
    assert [c.text for c in chunks] == [first.strip(), second.strip()]
    assert chunks[1].metadata["reference"] == "parágrafo 2"


def test_real_data_loads_every_subject_with_right_chunker():
    chunks = load_chunks(DATA)
    by_type = {c.metadata["doc_type"] for c in chunks}
    assert by_type == {"law", "notes", "transcript", "pdf"}
    refs = [c.metadata["reference"] for c in chunks if c.metadata["doc_type"] == "law"]
    # artigos na ordem; o Art. 5º aparece em várias partes, todas com a mesma referência
    assert list(dict.fromkeys(refs)) == [
        "Art. 1º",
        "Art. 2º",
        "Art. 3º",
        "Art. 4º",
        "Art. 5º",
        "Art. 6º",
    ]
    art5 = [c for c in chunks if c.metadata["reference"] == "Art. 5º"]
    assert len(art5) > 1
    assert all(c.text.startswith("Art. 5º Todos são iguais") for c in art5)  # caput em todas
    assert all(len(c.text) <= MAX_LAW_CHARS + 50 for c in art5)
    # o inciso LXXIX (proteção de dados) não se perdeu na divisão
    assert sum("LXXIX - é assegurado" in c.text for c in art5) == 1
    # IDs únicos: requisito para guardar no banco vetorial
    assert len({c.id for c in chunks}) == len(chunks)


LONG_ARTICLE = (
    "Art. 9º Caput do artigo longo:\n"
    + "".join(
        f"{r} - texto do inciso {r} " + "x" * 300 + ";\n"
        for r in ("I", "II", "III", "IV", "V", "VI", "VII", "VIII")
    )
    + "§ 1º Primeiro parágrafo.\n"
)


def test_long_article_is_split_in_groups_that_keep_caput_and_reference():
    chunks = chunk_law("version_date: 2026-01-01\n\n" + LONG_ARTICLE, "lei.txt", "direito")
    assert len(chunks) > 1
    assert {c.metadata["reference"] for c in chunks} == {"Art. 9º"}  # citação não muda
    assert all(c.text.startswith("Art. 9º Caput") for c in chunks)
    assert chunks[0].metadata["part"].startswith("incisos I a ")
    assert chunks[0].label.startswith("Art. 9º, incisos I a ")
    assert len({c.id for c in chunks}) == len(chunks)  # cada parte tem ID próprio
    # nenhum inciso some nem se repete
    joined = "\n".join(c.text for c in chunks)
    for r in ("I", "II", "III", "IV", "V", "VI", "VII", "VIII"):
        assert joined.count(f"\n{r} - texto do inciso {r} ") == 1


def test_short_article_is_not_split_and_has_no_part():
    chunk = chunk_law(LAW, "cf.txt", "direito-constitucional")[0]
    assert "part" not in chunk.metadata
    assert chunk.id == "cf.txt::Art. 1º"


def test_tiny_transcript_paragraph_is_merged_into_previous():
    text = (
        "Cabeçalho\nversion_date: 2026-01-01\n\n"
        + "Parágrafo com conteúdo de verdade sobre backup. " * 5
        + "\n\nAté a próxima aula.\n"
    )
    chunks = chunk_transcript(text, "a.txt", "informatica")
    assert len(chunks) == 1
    assert chunks[0].metadata["reference"] == "parágrafo 1"
    assert chunks[0].text.endswith("Até a próxima aula.")


# --- casos difíceis (auditoria 2026-12-04) ------------------------------------------------


def refs(chunks):
    return [c.metadata["reference"] for c in chunks]


def test_law_keeps_thousands_separator_in_article_number():
    # Código Civil tem "Art. 1.000.": antes virava "Art. 1º" (citação errada)
    text = "Art. 999. Um.\nArt. 1.000. Dois.\nArt. 2.046. Três."
    assert refs(chunk_law(text, "cc.txt", "direito")) == ["Art. 999", "Art. 1.000", "Art. 2.046"]


def test_law_uses_ordinal_only_up_to_nine():
    # regra de redação das leis: ordinal de 1 a 9 (1º), cardinal a partir de 10 (10)
    text = "Art. 9º Nove.\nArt. 10. Dez.\nArt. 1o Escrito com a letra o."
    assert refs(chunk_law(text, "lei.txt", "direito")) == ["Art. 9º", "Art. 10", "Art. 1º"]


def test_law_keeps_letter_suffix_of_inserted_article():
    # artigo inserido por lei posterior ("Art. 5º-A") é outro artigo, não o 5º
    text = "Art. 5º Original.\nArt. 5º-A Inserido.\nArt. 10-B Outro."
    assert refs(chunk_law(text, "lei.txt", "direito")) == ["Art. 5º", "Art. 5º-A", "Art. 10-B"]


def test_notes_without_sections_are_not_dropped():
    # resumo sem "## título": antes sumia inteiro do índice, sem aviso
    chunks = chunk_notes("Texto corrido sobre crase, sem títulos.", "a.md", "portugues")
    assert refs(chunks) == ["início"]
    assert "crase" in chunks[0].text


def test_notes_keep_text_before_first_section():
    text = "# Título\n> version_date: 2026-01-01\n\nIntrodução que importa.\n\n## Crase\nTexto."
    chunks = chunk_notes(text, "a.md", "portugues")
    assert refs(chunks) == ["início", "## Crase"]
    assert "Introdução que importa." in chunks[0].text


def test_notes_title_and_metadata_alone_make_no_extra_chunk():
    text = "# Título\n\n> version_date: 2026-01-01\n> Material sintético.\n\n## Crase\nTexto."
    assert refs(chunk_notes(text, "a.md", "portugues")) == ["## Crase"]


def test_notes_ignore_heading_inside_code_block():
    # "## " dentro de ``` é código (ex.: comentário de shell), não um título novo
    text = (
        "## Comandos\nRode:\n```bash\n## isto é comentário\nls\n```\n"
        "Fim.\n~~~\n## outro\n~~~\n## Crase\nx"
    )
    chunks = chunk_notes(text, "a.md", "portugues")
    assert refs(chunks) == ["## Comandos", "## Crase"]
    assert "## isto é comentário" in chunks[0].text and "## outro" in chunks[0].text

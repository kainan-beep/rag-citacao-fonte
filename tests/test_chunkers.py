from pathlib import Path

from src.ingest.chunkers import chunk_law, chunk_notes, chunk_transcript
from src.ingest.loader import load_chunks

DATA = Path(__file__).parent.parent / "data"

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
    assert [c.metadata["reference"] for c in chunks] == ["Art. 1º", "Art. 2º", "Art. 10º"]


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
    text = "Cabeçalho\nversion_date: 2026-01-01\n\nPrimeiro parágrafo.\n\nSegundo parágrafo.\n"
    chunks = chunk_transcript(text, "a.txt", "informatica")
    assert [c.text for c in chunks] == ["Primeiro parágrafo.", "Segundo parágrafo."]
    assert chunks[1].metadata["reference"] == "parágrafo 2"


def test_real_data_loads_every_subject_with_right_chunker():
    chunks = load_chunks(DATA)
    by_type = {c.metadata["doc_type"] for c in chunks}
    assert by_type == {"law", "notes", "transcript", "pdf"}
    refs = [c.metadata["reference"] for c in chunks if c.metadata["doc_type"] == "law"]
    assert refs == ["Art. 1º", "Art. 2º", "Art. 3º", "Art. 4º", "Art. 5º", "Art. 6º"]
    # IDs únicos: requisito para guardar no banco vetorial
    assert len({c.id for c in chunks}) == len(chunks)

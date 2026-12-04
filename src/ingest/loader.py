"""Loader: percorre assets/data/<materia>/ e escolhe o chunker certo para cada arquivo."""

from pathlib import Path

from pypdf import PdfReader

from src.ingest.chunkers import (
    Chunk,
    chunk_law,
    chunk_notes,
    chunk_pdf,
    chunk_transcript,
    read_version_date,
)

SUFFIXES = (".md", ".txt", ".pdf")


def detect_doc_type(path: Path, text: str) -> str:
    # Regra simples e explicável:
    # .md → resumo; .txt com "Art. N" no começo de linha → lei; outro .txt → transcrição
    if path.suffix == ".md":
        return "notes"
    if any(line.startswith("Art. ") for line in text.splitlines()):
        return "law"
    return "transcript"


CHUNKERS = {"law": chunk_law, "notes": chunk_notes, "transcript": chunk_transcript}


def make_ids_unique(chunks: list[Chunk]) -> list[Chunk]:
    """Duas seções com o mesmo título ("## Exemplos") gerariam o mesmo ID, e uma
    sobrescreveria a outra em silêncio. Aqui a segunda vira "## Exemplos (2)"."""
    seen: dict[str, int] = {}
    result = []
    for chunk in chunks:
        # conta pelo ID completo: partes do mesmo artigo ("Art. 5º::incisos I a XI") são
        # pedaços diferentes de propósito e não podem ser renomeadas
        key = chunk.id
        seen[key] = seen.get(key, 0) + 1
        if seen[key] > 1:
            ref = chunk.metadata["reference"]
            chunk = Chunk(chunk.text, {**chunk.metadata, "reference": f"{ref} ({seen[key]})"})
        result.append(chunk)
    return result


def load_pdf(path: Path, source: str, subject: str) -> list[Chunk]:
    reader = PdfReader(path)
    # version_date vem do campo "assunto" do PDF, no mesmo formato do cabeçalho dos .txt
    info_subject = (reader.metadata.subject if reader.metadata else None) or ""
    pages = [page.extract_text() or "" for page in reader.pages]
    return chunk_pdf(pages, source, subject, read_version_date(info_subject))


# Material com direito autoral fica em assets/data/private/<matéria>/: fora do Git
# e FORA da indexação por padrão, porque indexar envia o texto para a API de embeddings.
PRIVATE_DIR = "private"


def subject_of(path: Path, data_dir: Path) -> str:
    parts = path.relative_to(data_dir).parts
    # assets/data/portugues/x.md → "portugues"; assets/data/private/ia/aula.pdf → "ia"
    return parts[1] if parts[0] == PRIVATE_DIR and len(parts) > 2 else parts[0]


def load_file(path: Path, data_dir: Path) -> list[Chunk]:
    subject = subject_of(path, data_dir)  # nome da pasta = matéria
    source = path.relative_to(data_dir).as_posix()  # caminho relativo, igual em Windows e Linux
    if path.suffix == ".pdf":
        return make_ids_unique(load_pdf(path, source, subject))
    text = path.read_text(encoding="utf-8")
    return make_ids_unique(CHUNKERS[detect_doc_type(path, text)](text, source, subject))


def source_files(data_dir: Path, include_private: bool = False) -> list[Path]:
    """Arquivos das pastas de matéria (ignora o README de assets/data/). O private/ só entra com
    include_private=True: é uma decisão consciente, não um efeito colateral de rodar index."""
    files = []
    for p in sorted(data_dir.rglob("*")):
        if p.suffix not in SUFFIXES or p.parent == data_dir:
            continue
        parts = p.relative_to(data_dir).parts
        if parts[0] == PRIVATE_DIR and (not include_private or len(parts) < 3):
            continue  # privado sem permissão, ou solto em assets/data/private/ sem pasta de matéria
        files.append(p)
    return files


def load_chunks(data_dir: Path, include_private: bool = False) -> list[Chunk]:
    return [
        chunk
        for path in source_files(data_dir, include_private)
        for chunk in load_file(path, data_dir)
    ]

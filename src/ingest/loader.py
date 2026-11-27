"""Loader: percorre data/<materia>/ e escolhe o chunker certo para cada arquivo."""

from pathlib import Path

from src.ingest.chunkers import Chunk, chunk_law, chunk_notes, chunk_transcript


def detect_doc_type(path: Path, text: str) -> str:
    # Regra simples e explicável:
    # .md → resumo; .txt com "Art. N" no começo de linha → lei; outro .txt → transcrição
    if path.suffix == ".md":
        return "notes"
    if any(line.startswith("Art. ") for line in text.splitlines()):
        return "law"
    return "transcript"


CHUNKERS = {"law": chunk_law, "notes": chunk_notes, "transcript": chunk_transcript}


def load_file(path: Path, data_dir: Path) -> list[Chunk]:
    text = path.read_text(encoding="utf-8")
    subject = path.relative_to(data_dir).parts[0]  # nome da pasta = matéria
    source = path.relative_to(data_dir).as_posix()  # caminho relativo, igual em Windows e Linux
    return CHUNKERS[detect_doc_type(path, text)](text, source, subject)


def load_chunks(data_dir: Path) -> list[Chunk]:
    chunks = []
    for path in sorted(data_dir.rglob("*")):
        # só arquivos de texto dentro de uma pasta de matéria (ignora data/README.md)
        if path.suffix in (".md", ".txt") and path.parent != data_dir:
            chunks.extend(load_file(path, data_dir))
    return chunks

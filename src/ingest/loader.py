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


def make_ids_unique(chunks: list[Chunk]) -> list[Chunk]:
    """Duas seções com o mesmo título ("## Exemplos") gerariam o mesmo ID, e uma
    sobrescreveria a outra em silêncio. Aqui a segunda vira "## Exemplos (2)"."""
    seen: dict[str, int] = {}
    result = []
    for chunk in chunks:
        ref = chunk.metadata["reference"]
        seen[ref] = seen.get(ref, 0) + 1
        if seen[ref] > 1:
            chunk = Chunk(chunk.text, {**chunk.metadata, "reference": f"{ref} ({seen[ref]})"})
        result.append(chunk)
    return result


def load_file(path: Path, data_dir: Path) -> list[Chunk]:
    text = path.read_text(encoding="utf-8")
    subject = path.relative_to(data_dir).parts[0]  # nome da pasta = matéria
    source = path.relative_to(data_dir).as_posix()  # caminho relativo, igual em Windows e Linux
    return make_ids_unique(CHUNKERS[detect_doc_type(path, text)](text, source, subject))


def source_files(data_dir: Path) -> list[Path]:
    # só arquivos de texto dentro de uma pasta de matéria (ignora data/README.md)
    return [
        p
        for p in sorted(data_dir.rglob("*"))
        if p.suffix in (".md", ".txt") and p.parent != data_dir
    ]


def load_chunks(data_dir: Path) -> list[Chunk]:
    return [chunk for path in source_files(data_dir) for chunk in load_file(path, data_dir)]

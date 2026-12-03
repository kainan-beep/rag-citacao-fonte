"""Chunkers: dividem cada tipo de documento pela sua estrutura natural.

Todos devolvem a mesma coisa (lista de Chunk), então o resto do sistema
não precisa saber se o pedaço veio de uma lei, de um resumo ou de uma aula.
"""

import re
from dataclasses import dataclass

# "Art. 1º", "Art. 5º", "Art. 10." — início de artigo no começo da linha
ARTICLE_RE = re.compile(r"^Art\. (\d+)(º|\.)?", re.MULTILINE)
# "## Crase" — título de seção em Markdown
SECTION_RE = re.compile(r"^## (.+)$", re.MULTILINE)
# "version_date: 2026-11-27" no cabeçalho do arquivo
VERSION_RE = re.compile(r"^version_date:\s*(\S+)", re.MULTILINE)


@dataclass(frozen=True)
class Chunk:
    text: str
    metadata: dict

    @property
    def id(self) -> str:
        # ID estável: o mesmo artigo do mesmo arquivo sempre gera o mesmo ID.
        # Isso vai ser essencial na etapa 2 (indexação incremental).
        return f"{self.metadata['source']}::{self.metadata['reference']}"


def read_version_date(text: str) -> str:
    match = VERSION_RE.search(text)
    return match.group(1) if match else "unknown"


def _meta(source: str, subject: str, doc_type: str, reference: str, version_date: str) -> dict:
    return {
        "source": source,
        "subject": subject,
        "doc_type": doc_type,
        "reference": reference,
        "version_date": version_date,
    }


def chunk_law(text: str, source: str, subject: str) -> list[Chunk]:
    """Um chunk por artigo. Incisos e parágrafos ficam junto do seu artigo."""
    version_date = read_version_date(text)
    starts = list(ARTICLE_RE.finditer(text))
    chunks = []
    for i, match in enumerate(starts):
        # o artigo vai do seu "Art. N" até o próximo "Art." (ou o fim do texto)
        end = starts[i + 1].start() if i + 1 < len(starts) else len(text)
        body = text[match.start() : end].strip()
        reference = f"Art. {match.group(1)}º"
        chunks.append(Chunk(body, _meta(source, subject, "law", reference, version_date)))
    return chunks


def chunk_notes(text: str, source: str, subject: str) -> list[Chunk]:
    """Um chunk por seção '## Título' de um resumo em Markdown."""
    version_date = read_version_date(text)
    starts = list(SECTION_RE.finditer(text))
    chunks = []
    for i, match in enumerate(starts):
        end = starts[i + 1].start() if i + 1 < len(starts) else len(text)
        body = text[match.start() : end].strip()
        reference = f"## {match.group(1).strip()}"
        chunks.append(Chunk(body, _meta(source, subject, "notes", reference, version_date)))
    return chunks


def chunk_transcript(text: str, source: str, subject: str) -> list[Chunk]:
    """Um chunk por parágrafo. A fala de aula não tem títulos, mas tem parágrafos.

    O primeiro bloco é o cabeçalho (origem, tema, version_date) e é ignorado.
    """
    version_date = read_version_date(text)
    blocks = [b.strip() for b in re.split(r"\n\s*\n", text) if b.strip()]
    paragraphs = blocks[1:]
    return [
        Chunk(p, _meta(source, subject, "transcript", f"parágrafo {n}", version_date))
        for n, p in enumerate(paragraphs, start=1)
    ]


def chunk_pdf(pages: list[str], source: str, subject: str, version_date: str) -> list[Chunk]:
    """Um chunk por página. PDF não tem estrutura confiável de títulos para extrair,
    mas a página é o que o aluno usa para se localizar ("está na p. 12")."""
    return [
        Chunk(text.strip(), _meta(source, subject, "pdf", f"p. {n}", version_date))
        for n, text in enumerate(pages, start=1)
        if text.strip()  # página em branco (ou só imagem) não vira chunk
    ]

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
# dentro de um artigo: "XLII - ...", "§ 1º ...", "Parágrafo único. ..." no começo da linha
UNIT_RE = re.compile(r"^(?:([IVXLCDM]+) -|(§ \d+º)|(Parágrafo único))", re.MULTILINE)

# Limites medidos nos dados (2026-12-03): o maior pedaço, fora o Art. 5º, tem 1.026 caracteres;
# o Art. 5º tem 13.464 e, inteiro, virava um vetor "diluído" que a busca descartava (eval).
MAX_LAW_CHARS = 2000
# O menor pedaço de aula tinha 74 caracteres ("Na próxima aula...") e ocupava vaga na busca.
MIN_TRANSCRIPT_CHARS = 150


@dataclass(frozen=True)
class Chunk:
    text: str
    metadata: dict

    @property
    def id(self) -> str:
        # ID estável: o mesmo artigo do mesmo arquivo sempre gera o mesmo ID.
        # Artigo dividido em partes: cada parte ganha o trecho no ID ("Art. 5º::incisos I a X").
        base = f"{self.metadata['source']}::{self.metadata['reference']}"
        part = self.metadata.get("part")
        return f"{base}::{part}" if part else base

    @property
    def label(self) -> str:
        return display_reference(self.metadata)


def display_reference(meta: dict) -> str:
    """Como o pedaço aparece no prompt e na citação: 'Art. 5º, incisos XLII a LX'."""
    part = meta.get("part")
    return f"{meta['reference']}, {part}" if part else meta["reference"]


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
        meta = _meta(source, subject, "law", reference, version_date)
        chunks.extend(split_long_article(body, meta))
    return chunks


def _unit_label(m: re.Match) -> str:
    return m.group(1) or m.group(2) or "parágrafo único"


def split_long_article(body: str, meta: dict) -> list[Chunk]:
    """Artigo curto: 1 chunk. Artigo longo: grupos de incisos/parágrafos de até MAX_LAW_CHARS.

    Cada parte começa com o caput ("Art. 5º Todos são iguais perante a lei..."), para não
    perder o contexto, e a referência continua "Art. 5º": a citação não muda, só fica mais
    precisa com o campo "part" ("incisos XLII a LX").
    """
    units = list(UNIT_RE.finditer(body))
    if len(body) <= MAX_LAW_CHARS or not units:
        return [Chunk(body, meta)]
    caput = body[: units[0].start()].strip()
    pieces = [
        (_unit_label(m), body[m.start() : units[i + 1].start() if i + 1 < len(units) else None])
        for i, m in enumerate(units)
    ]
    groups: list[list[tuple[str, str]]] = [[]]
    for label, piece in pieces:
        current = len(caput) + sum(len(p) for _, p in groups[-1])
        if groups[-1] and current + len(piece) > MAX_LAW_CHARS:
            groups.append([])
        groups[-1].append((label, piece.strip()))
    chunks = []
    for group in groups:
        first, last = group[0][0], group[-1][0]
        part = first if first == last else f"{first} a {last}"
        part = f"incisos {part}" if first[0] in "IVXLCDM" else part
        text = caput + "\n" + "\n".join(p for _, p in group)
        chunks.append(Chunk(text, {**meta, "part": part}))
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
    Parágrafos com menos de MIN_TRANSCRIPT_CHARS ("Até a próxima aula") não ensinam nada
    sozinhos: são juntados ao parágrafo anterior, que mantém a sua referência.
    """
    version_date = read_version_date(text)
    blocks = [b.strip() for b in re.split(r"\n\s*\n", text) if b.strip()]
    chunks: list[Chunk] = []
    for n, p in enumerate(blocks[1:], start=1):
        if len(p) < MIN_TRANSCRIPT_CHARS and chunks:
            prev = chunks.pop()
            chunks.append(Chunk(prev.text + "\n\n" + p, prev.metadata))
        else:
            chunks.append(
                Chunk(p, _meta(source, subject, "transcript", f"parágrafo {n}", version_date))
            )
    return chunks


def chunk_pdf(pages: list[str], source: str, subject: str, version_date: str) -> list[Chunk]:
    """Um chunk por página. PDF não tem estrutura confiável de títulos para extrair,
    mas a página é o que o aluno usa para se localizar ("está na p. 12")."""
    return [
        Chunk(text.strip(), _meta(source, subject, "pdf", f"p. {n}", version_date))
        for n, text in enumerate(pages, start=1)
        if text.strip()  # página em branco (ou só imagem) não vira chunk
    ]

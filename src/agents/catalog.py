"""Perguntas sobre o acervo: "quantos artigos tem o material?", "liste os documentos".

A busca por semelhança traz os 3 trechos mais parecidos com a pergunta; para contar ou
listar o TODO, ela erra sempre. Aqui a resposta vem de SQL nos metadados
(VectorStore.catalog), sem LLM: exata, grátis e instantânea.

Reconhecer a pergunta é deliberadamente estreito: "quantos/liste" + o que contar + só
palavras de "no material". "Quantos artigos tratam de direitos sociais?" tem um assunto, e
contar por assunto exige ler o conteúdo: continua indo para o RAG.
"""

import re
import unicodedata

from src.retrieval.store import CatalogEntry

ASK_RE = re.compile(r"^(quantos|quantas|liste|listar|lista|mostre|quais sao|quais)\s+(.*)$")
# o que dá para contar → (nome no singular, plural)
NOUNS = {
    "artigos": "artigos",
    "documentos": "documentos",
    "arquivos": "documentos",
    "materias": "materias",
    "assuntos": "materias",
    "paginas": "paginas",
    "secoes": "secoes",
    "trechos": "trechos",
    "pedacos": "trechos",
    "chunks": "trechos",
}
# palavras que só dizem "no material todo"; qualquer outra coisa é assunto → RAG
SCOPE = set(
    "o a os as de do da dos das no na nos nas em ha tem tem existe existem possui estao "
    "indexados indexadas indexado total ao todo todos todas material acervo indice base "
    "que aqui sao foram".split()
)
SINGULAR = {
    "artigos": "artigo",
    "documentos": "documento",
    "matérias": "matéria",
    "páginas": "página",
    "seções": "seção",
}
LABELS = {
    "artigos": "artigos",
    "documentos": "documentos",
    "materias": "matérias",
    "paginas": "páginas",
    "secoes": "seções",
    "trechos": "trechos",
}


def _plain(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.lower())
    text = "".join(c for c in text if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9 ]", " ", text).strip()


def _parse(question: str) -> tuple[str, bool] | None:
    """(o que contar, se é para listar) ou None se não é pergunta sobre o acervo."""
    match = ASK_RE.match(_plain(question))
    if not match:
        return None
    verb, rest = match.groups()
    words = rest.split()
    nouns = [NOUNS[w] for w in words if w in NOUNS]
    others = [w for w in words if w not in NOUNS and w not in SCOPE]
    if len(nouns) != 1 or others:
        return None
    return nouns[0], not verb.startswith("quant")


def _items(kind: str, entries: list[CatalogEntry]) -> list[str]:
    if kind == "documentos":
        return [e.source for e in entries]
    if kind == "materias":
        return sorted({e.subject for e in entries})
    doc_type = {"artigos": "law", "paginas": "pdf", "secoes": "notes"}.get(kind)
    if doc_type:
        # "## Crase" → "Crase": o "##" é marcação do Markdown, não parte do nome
        return [r.lstrip("# ") for e in entries if e.doc_type == doc_type for r in e.references]
    return []


def is_catalog_question(question: str) -> bool:
    """Barato (só regex): decide antes de varrer o índice."""
    return _parse(question) is not None


def answer_catalog(question: str, entries: list[CatalogEntry]) -> str | None:
    parsed = _parse(question)
    if parsed is None:
        return None
    kind, listing = parsed
    if not entries:
        return "O índice está vazio: nenhum documento indexado ainda."
    label = LABELS[kind]
    if kind == "trechos":
        total = sum(e.chunks for e in entries)
        docs = len(entries)
        return f"O índice tem {total} trechos, em {docs} documentos. (Contagem por SQL no índice.)"
    items = _items(kind, entries)
    # lista pedida: todos os itens; contagem: os itens só se forem poucos
    show = items if listing or len(items) <= 10 else []
    detail = f": {', '.join(show)}" if show else ""
    noun = SINGULAR[label] if len(items) == 1 else label
    return f"O material tem {len(items)} {noun}{detail}. (Contagem por SQL no índice.)"

"""Indexação incremental: compara o que está no disco com o registro e só mexe no que mudou.

Para cada arquivo:
  id novo                     → gera embedding e insere   (inserted)
  id existe, estado mudou     → gera embedding e troca    (updated)
  id existe, estado igual     → não faz nada              (skipped)  ← economia de API
  id no registro, sumiu       → apaga do banco vetorial e do registro (removed)
  arquivo não pôde ser lido   → não mexe em nada dele     (failed)
  no registro, mas sem vetor  → reindexa (o banco foi apagado ou recriado)

"Estado" = hash do texto + version_date + modelo de embedding. Mudou qualquer um, reindexa.

Ordem de segurança: primeiro o banco vetorial, DEPOIS o registro. Se cair no meio, o registro
continua com o estado antigo e a próxima execução refaz o trabalho. Como o banco vetorial faz
upsert pelo id, refazer não duplica nada (idempotente).
"""

import logging
from dataclasses import dataclass, fields
from pathlib import Path

from pypdf.errors import PdfReadError

from src.ingest.chunkers import Chunk
from src.ingest.hashing import content_hash
from src.ingest.loader import load_file, source_files
from src.ingest.registry import IndexedState, Registry
from src.ingest.screening import screen
from src.llm_client import LLMClient
from src.retrieval.store import VectorStore

log = logging.getLogger(__name__)


@dataclass
class SyncReport:
    inserted: int = 0
    updated: int = 0
    skipped: int = 0
    removed: int = 0
    failed: int = 0  # arquivos que não puderam ser lidos
    quarantined: int = 0  # trechos suspeitos de prompt injection, fora do índice

    def add(self, other: "SyncReport") -> None:
        for f in fields(self):
            setattr(self, f.name, getattr(self, f.name) + getattr(other, f.name))

    def __str__(self) -> str:
        text = (
            f"{self.inserted} inseridos, {self.updated} atualizados, "
            f"{self.skipped} ignorados, {self.removed} removidos"
        )
        if self.quarantined:
            text += f", {self.quarantined} em quarentena"
        return text + (f", {self.failed} arquivos com erro" if self.failed else "")


def state_of(chunk: Chunk, embed_model: str) -> IndexedState:
    return IndexedState(content_hash(chunk.text), chunk.metadata["version_date"], embed_model)


def sync_source(
    source: str, chunks: list[Chunk], llm: LLMClient, store: VectorStore, registry: Registry
) -> SyncReport:
    report = SyncReport()
    # quarentena aqui, no único caminho que grava no banco: nenhum chamador escapa do filtro.
    # O trecho suspeito não entra; se já estava indexado, sai (vira "removido" abaixo)
    chunks, quarantined = screen(chunks)
    for q in quarantined:
        log.warning(
            "quarentena: %s, %s (%s): não indexado", source, q.chunk.metadata["reference"], q.reason
        )
    report.quarantined = len(quarantined)
    previous = registry.indexed_for(source)  # {chunk_id: estado} da última indexação
    # Confere o registro com o banco: se alguém apagou o vectors.db (ou a tabela mudou),
    # o registro diria "já indexado" para vetores que não existem mais, e a busca ficaria
    # vazia para sempre. O que o registro lembra mas o banco não tem é tratado como novo.
    in_store = store.existing_ids(list(previous))
    lost = [i for i in previous if i not in in_store]
    if lost:
        log.warning("%s: %d chunks no registro sem vetor no banco; reindexando", source, len(lost))
        previous = {i: s for i, s in previous.items() if i in in_store}
    current = {c.id: (c, state_of(c, llm.embed_model)) for c in chunks}

    to_embed: list[tuple[Chunk, IndexedState]] = []
    for chunk_id, (chunk, state) in current.items():
        old = previous.get(chunk_id)
        if old is None:
            report.inserted += 1
            to_embed.append((chunk, state))
        elif old != state:  # texto, data ou modelo de embedding mudou
            report.updated += 1
            to_embed.append((chunk, state))
        else:
            report.skipped += 1

    removed_ids = [i for i in previous if i not in current]
    report.removed = len(removed_ids)

    if to_embed:
        # o hash também vai para os metadados do banco vetorial (requisito do projeto)
        chunks_to_save = [
            Chunk(c.text, {**c.metadata, "content_hash": s.content_hash}) for c, s in to_embed
        ]
        embeddings = llm.embed_documents([c.text for c in chunks_to_save])
        store.upsert(chunks_to_save, embeddings)  # 1º o banco vetorial...
        registry.save(source, [(c.id, s) for c, s in to_embed])  # ...2º o registro
    if removed_ids:
        store.delete(removed_ids)
        registry.delete(removed_ids)
    return report


def sync_directory(
    data_dir: Path,
    llm: LLMClient,
    store: VectorStore,
    registry: Registry,
    include_private: bool = False,
) -> SyncReport:
    total = SyncReport()
    seen = set()
    if not include_private:
        # o que já foi indexado de assets/data/private/ não foi "apagado": só não foi olhado agora
        seen |= {s for s in registry.sources() if s.startswith("private/")}
    for path in source_files(data_dir, include_private):
        source = path.relative_to(data_dir).as_posix()
        # marcado como "visto" ANTES de ler: se a leitura falhar, o arquivo não pode
        # ser confundido com um arquivo apagado (o que removeria os chunks dele)
        seen.add(source)
        try:
            chunks = load_file(path, data_dir)
        except (OSError, UnicodeDecodeError, PdfReadError):
            log.exception("não consegui ler %s; mantendo o que já estava indexado", source)
            total.failed += 1
            continue
        total.add(sync_source(source, chunks, llm, store, registry))

    # arquivos que estavam no registro e foram apagados do disco
    for source in registry.sources() - seen:
        total.add(sync_source(source, [], llm, store, registry))

    log.info("sync: %s", total)
    return total

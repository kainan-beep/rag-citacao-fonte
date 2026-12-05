"""Memória criptografada em repouso (RAG_MEMORY_KEY): o que fica no disco não é legível.

- a conversa é cifrada (Fernet: AES + HMAC, da biblioteca cryptography);
- o user_id vira pseudônimo (HMAC com a chave): dá para buscar, não dá para ler (LGPD, art. 13);
- banco antigo em texto puro é migrado na 1ª abertura com a chave.
"""

import pytest
from cryptography.fernet import Fernet

from src.memory.store import MemoryKeyError, MemoryStore

PRIVATE_TEXT = "conversa-secreta-da-ana-42"


@pytest.fixture
def key():
    return Fernet.generate_key().decode()


def fill(store):
    store.add_message("ana-silva", "human", PRIVATE_TEXT)
    store.log_study("ana-silva", "constitucional", "Art. 5º", "mistake")


def test_encrypted_file_hides_content_and_user_id(tmp_path, key):
    path = tmp_path / "m.db"
    store = MemoryStore(str(path), key=key)
    fill(store)
    assert store.recent_messages("ana-silva") == [("human", PRIVATE_TEXT)]
    assert store.profile("ana-silva").open_mistakes == ["Art. 5º"]
    store.close()
    raw = path.read_bytes()
    assert PRIVATE_TEXT.encode() not in raw and b"ana-silva" not in raw


def test_plaintext_db_is_migrated_on_first_open_with_key(tmp_path, key):
    path = tmp_path / "m.db"
    plain = MemoryStore(str(path), key="")
    fill(plain)
    plain.close()
    store = MemoryStore(str(path), key=key)
    assert store.recent_messages("ana-silva") == [("human", PRIVATE_TEXT)]
    assert store.profile("ana-silva").open_mistakes == ["Art. 5º"]
    store.close()
    raw = path.read_bytes()
    assert PRIVATE_TEXT.encode() not in raw and b"ana-silva" not in raw  # nem nas páginas livres


def test_encrypted_db_without_key_fails_clearly(tmp_path, key):
    path = tmp_path / "m.db"
    fill(MemoryStore(str(path), key=key))
    with pytest.raises(MemoryKeyError, match="RAG_MEMORY_KEY"):
        MemoryStore(str(path), key="")


def test_wrong_key_fails_clearly(tmp_path, key):
    path = tmp_path / "m.db"
    fill(MemoryStore(str(path), key=key))
    # chave errada muda o pseudônimo: sem conferência, a memória pareceria só vazia, sem erro
    with pytest.raises(MemoryKeyError, match="chave"):
        MemoryStore(str(path), key=Fernet.generate_key().decode())


def test_invalid_key_format_says_how_to_generate(tmp_path):
    with pytest.raises(MemoryKeyError, match="Fernet.generate_key"):
        MemoryStore(str(tmp_path / "m.db"), key="curta-demais")


def test_forget_works_on_encrypted_memory(tmp_path, key):
    store = MemoryStore(str(tmp_path / "m.db"), key=key)
    fill(store)
    assert store.forget("ana-silva") == 2
    assert store.recent_messages("ana-silva") == []


def test_key_comes_from_env_by_default(tmp_path, key, monkeypatch):
    monkeypatch.setenv("RAG_MEMORY_KEY", key)
    path = tmp_path / "m.db"
    store = MemoryStore(str(path))
    fill(store)
    store.close()
    assert PRIVATE_TEXT.encode() not in path.read_bytes()


def test_migration_runs_once_even_if_two_processes_race(tmp_path, key):
    # revisão do PR #8: dois processos (API e chat) abrindo o banco antigo ao mesmo tempo
    # viam user_version = 0 e migravam os dois: texto cifrado duas vezes, id com HMAC de HMAC.
    # A migração confere a versão de novo DENTRO da transação exclusiva.
    path = tmp_path / "m.db"
    fill(MemoryStore(str(path), key=""))
    first = MemoryStore(str(path), key=key)  # migrou
    first._encrypt_existing_rows()  # o 2º processo chegando atrasado: não pode migrar de novo
    assert first.recent_messages("ana-silva") == [("human", PRIVATE_TEXT)]
    assert first.profile("ana-silva").open_mistakes == ["Art. 5º"]

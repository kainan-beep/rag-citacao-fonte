"""Autenticação por chave de API (cabeçalho X-API-Key).

- Chaves em RAG_API_KEYS no .env, separadas por vírgula: uma por cliente, para poder revogar
  uma sem trocar as outras. Mínimo de 32 caracteres (gerar com `secrets.token_urlsafe(32)`).
- Sem chave configurada, a API fica aberta, e por isso o `serve` só aceita host local.
- A comparação é em tempo constante (hmac.compare_digest): o tempo de resposta não revela
  quantos caracteres do palpite estavam certos.
"""

import hmac
import os

MIN_KEY_LENGTH = 32
LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}


def load_api_keys() -> frozenset[str]:
    keys = {k.strip() for k in os.environ.get("RAG_API_KEYS", "").split(",") if k.strip()}
    if any(len(k) < MIN_KEY_LENGTH for k in keys):
        # não repete a chave na mensagem: erro de inicialização costuma ir para o log
        raise ValueError(
            f"RAG_API_KEYS: toda chave precisa de pelo menos {MIN_KEY_LENGTH} caracteres "
            '(gere com: python -c "import secrets; print(secrets.token_urlsafe(32))")'
        )
    return frozenset(keys)


def is_valid_key(given: str | None, keys: frozenset[str]) -> bool:
    if not given:
        return False
    # compara com todas, sem parar na primeira: o tempo não depende de qual chave bateu
    matches = [hmac.compare_digest(given.encode(), k.encode()) for k in keys]
    return any(matches)


def is_local_host(host: str) -> bool:
    return host in LOCAL_HOSTS


def is_public_demo() -> bool:
    """RAG_PUBLIC_DEMO=1: demo aberta (sem chave), com limite por IP e teto diário."""
    return os.environ.get("RAG_PUBLIC_DEMO", "").strip() == "1"

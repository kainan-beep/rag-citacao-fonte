"""Hash do conteúdo: a "impressão digital" de cada chunk."""

import hashlib
import re


def normalize(text: str) -> str:
    # Junta espaços, tabs e quebras de linha num espaço só.
    # Assim, trocar CRLF por LF ou um espaço a mais NÃO conta como mudança de conteúdo.
    return re.sub(r"\s+", " ", text).strip()


def content_hash(text: str) -> str:
    # SHA-256: mesma entrada → mesmo hash; qualquer letra diferente → hash totalmente diferente
    return hashlib.sha256(normalize(text).encode("utf-8")).hexdigest()

"""Hash do conteúdo: a "impressão digital" de cada chunk."""

import hashlib
import re
import unicodedata


def normalize(text: str) -> str:
    # 1) NFC: "ç", "º", "á" podem ser gravados como 1 caractere ou como letra + acento
    #    separado. Na tela são idênticos, nos bytes não. NFC escolhe sempre a mesma forma.
    text = unicodedata.normalize("NFC", text)
    # 2) Junta espaços, tabs e quebras de linha num espaço só.
    #    Assim, trocar CRLF por LF ou um espaço a mais NÃO conta como mudança de conteúdo.
    return re.sub(r"\s+", " ", text).strip()


def content_hash(text: str) -> str:
    # SHA-256: mesma entrada → mesmo hash; qualquer letra diferente → hash totalmente diferente.
    # Chance de dois textos diferentes darem o mesmo hash: menor que a de um meteoro cair
    # no seu PC durante a indexação.
    return hashlib.sha256(normalize(text).encode("utf-8")).hexdigest()

"""Os links da documentação continuam certos?

O README aponta para testes pela linha ("tests/test_rag.py#L54"). Se alguém mover o teste,
o link passaria a apontar para outra coisa, em silêncio. Estes testes falham antes disso.
"""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
DOCS = [ROOT / "README.md", ROOT / "README.en.md", *sorted((ROOT / "document").rglob("*.md"))]
LINK_RE = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)")
TEST_ANCHOR_RE = re.compile(r"(tests/[\w/]+\.py)#L(\d+)$")


def relative_links(doc: Path) -> list[str]:
    return [
        target
        for target in LINK_RE.findall(doc.read_text(encoding="utf-8"))
        if not target.startswith(("http://", "https://", "#", "mailto:"))
    ]


@pytest.mark.parametrize("doc", DOCS, ids=lambda p: p.name)
def test_relative_links_point_to_existing_files(doc):
    missing = [
        target for target in relative_links(doc) if not (doc.parent / target.split("#")[0]).exists()
    ]
    assert missing == [], f"links quebrados em {doc.name}: {missing}"


@pytest.mark.parametrize("doc", DOCS, ids=lambda p: p.name)
def test_links_to_tests_land_on_a_test_definition(doc):
    for target in relative_links(doc):
        match = TEST_ANCHOR_RE.search(target)
        if not match:
            continue
        test_file = (doc.parent / target.split("#")[0]).resolve()
        line = test_file.read_text(encoding="utf-8").splitlines()[int(match.group(2)) - 1]
        assert line.startswith("def test_"), f"{doc.name}: {target} aponta para: {line!r}"

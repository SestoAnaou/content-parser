import json
import re
from pathlib import Path
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "static"


def test_shared_catalog():
    catalog = json.loads((STATIC / "messages.json").read_text())
    for key, values in catalog.items():
        assert set(values) == {"en", "ja", "ko"}
        for text in values.values():
            assert text.strip() and not re.search(r'[<>"]', text)
            assert sorted(re.findall(r"{\w+}", text)) == sorted(
                re.findall(r"{\w+}", key)
            )
    page = BeautifulSoup((STATIC / "index.html").read_text(), "html.parser")
    labels = list(page.stripped_strings)
    for el in page.find_all(True):
        labels.extend(
            el[a] for a in ["title", "placeholder", "aria-label"] if el.has_attr(a)
        )
    labels.extend(
        re.findall(
            r"""\bt\('([^']+)'\)""",
            "\n".join(p.read_text() for p in STATIC.glob("*.js")),
        )
    )
    labels.extend(
        re.findall(r'tr\("([^"]+)"\)', (ROOT / "macos/main.swift").read_text())
    )
    missing = {
        s
        for s in labels
        if re.search("[一-龥]", s)
        and s not in catalog
        and s not in ("简体中文", "日本語")
    }
    assert not missing

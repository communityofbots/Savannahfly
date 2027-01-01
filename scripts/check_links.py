#!/usr/bin/env python3
"""Check internal links and local asset references in the generated site."""

from __future__ import annotations

import re
import sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlparse

ROOT = Path(__file__).resolve().parents[1]
SKIP_DIRS = {".git", "source", "scripts", ".cache", "__pycache__"}


class LinkParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.links: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        data = dict(attrs)
        for key in ("href", "src"):
            if data.get(key):
                self.links.append(data[key])
        srcset = data.get("srcset")
        if srcset:
            for part in srcset.split(","):
                url = part.strip().split(" ")[0]
                if url:
                    self.links.append(url)


def html_files() -> list[Path]:
    files = []
    for path in ROOT.rglob("*.html"):
        if any(part in SKIP_DIRS for part in path.parts):
            continue
        files.append(path)
    return files


def resolve(url: str) -> Path | None:
    parsed = urlparse(url)
    if parsed.scheme in {"http", "https", "mailto", "tel", "javascript"}:
        return None
    if url.startswith("#"):
        return None
    path = unquote(parsed.path)
    if not path:
        return None
    if path.startswith("/"):
        target = ROOT / path.lstrip("/")
    else:
        return None
    if path.endswith("/") or target.is_dir():
        target = target / "index.html"
    return target


def main() -> int:
    missing = []
    checked = 0
    pages = html_files()
    for page in pages:
        parser = LinkParser()
        parser.feed(page.read_text(encoding="utf-8", errors="replace"))
        for link in parser.links:
            target = resolve(link)
            if target is None:
                continue
            checked += 1
            if not target.exists():
                missing.append((str(page.relative_to(ROOT)), link, str(target.relative_to(ROOT))))
    print(f"HTML pages: {len(pages)}")
    print(f"Internal references checked: {checked}")
    print(f"Missing: {len(missing)}")
    for page, link, target in missing[:80]:
        print(f"  {page} -> {link} ({target})")
    if len(missing) > 80:
        print(f"  ... {len(missing) - 80} more")
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main())

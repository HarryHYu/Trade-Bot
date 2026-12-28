"""The cells of an Excel file (.xlsx) as text, without another library: the exchange in Hong Kong publishes its lists that way."""
from __future__ import annotations

import html
import io
import re
import zipfile

NS = r"(?:\w+:)?"                                     # some programs write <x:row> instead of <row>
MAX = 80_000_000                                      # characters unpacked: a small file can hide a very large one


def _read(z: zipfile.ZipFile, name: str) -> str:
    if z.getinfo(name).file_size > MAX:
        raise ValueError(f"{name}: too large")
    return z.read(name).decode("utf-8")


def _words(xml: str) -> str:
    return html.unescape("".join(re.findall(rf"<{NS}t\b[^>]*>(.*?)</{NS}t>", xml, re.S)))


def rows(blob: bytes) -> list[list[str]]:
    """First sheet, row by row; an empty cell is an empty text, so that columns keep their places."""
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        names = z.namelist()
        shared = [_words(x) for x in re.findall(rf"<{NS}si\b[^>]*>(.*?)</{NS}si>", _read(z, "xl/sharedStrings.xml"), re.S)] if "xl/sharedStrings.xml" in names else []
        sheet = _read(z, min((n for n in names if re.fullmatch(r"xl/worksheets/sheet\d+\.xml", n)), key=lambda n: int(re.sub(r"\D", "", n))))
    out = []
    for row in re.findall(rf"<{NS}row\b[^>]*?(?:/>|>(.*?)</{NS}row>)", sheet, re.S):
        cells: list[str] = []
        for head, body in re.findall(rf"<{NS}c\b([^>]*?)(?:/>|>(.*?)</{NS}c>)", row, re.S):
            ref = re.search(r'\br="([A-Z]+)\d+"', head)
            at = sum((ord(ch) - 64) * 26 ** i for i, ch in enumerate(reversed(ref[1]))) - 1 if ref else len(cells)
            v = re.search(rf"<{NS}v>(.*?)</{NS}v>", body or "", re.S)
            text = "" if not body else shared[int(v[1])] if v and 't="s"' in head else html.unescape(v[1]) if v else _words(body)
            cells += [""] * (min(at, 1000) + 1 - len(cells))
            cells[min(at, 1000)] = text
        out.append(cells)
    return out

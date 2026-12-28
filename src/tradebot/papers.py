"""First-hand papers as text. Until 28 December 2026 whoever opened a PDF got its raw bytes, and three official sites answered with an empty shell: "go to where it is written down first" was asked of the
scouts and could not be done, since company notices, court papers, tenders and price lists are PDFs nearly everywhere."""
from __future__ import annotations

import html
import re
import subprocess
import sys
import time

import httpx

UA = {"User-Agent": "Mozilla/5.0 (tradebot research)"}
PAGES, ALL_PAGES = 40, 400                  # what is read to be paged through, and what is read to look for a word in it
# In a process of its own, with an end to its time and memory: anybody can have written this file.
_READER = """
import io, resource, sys, time
end, most = time.monotonic() + float(sys.argv[1]), int(sys.argv[2])
resource.setrlimit(resource.RLIMIT_AS, (1500 * 2**20,) * 2)
import pypdf
r = pypdf.PdfReader(io.BytesIO(sys.stdin.buffer.read()))
if r.is_encrypted: r.decrypt("")
n, out = len(r.pages), []
for p in r.pages[:most]:
    if time.monotonic() > end: break
    out.append(p.extract_text() or "")
out.insert(0, f"[PDF, {n} pages{f', the first {len(out)} read' if n > len(out) else ''}]")
sys.stdout.buffer.write("\\n".join(out).encode("utf-8", "replace"))
"""


def pdf_text(data: bytes, seconds: float = 30, pages: int | None = None) -> str:
    try:
        r = subprocess.run([sys.executable, "-I", "-c", _READER, str(seconds * .7), str(PAGES if pages is None else pages)], input=data, capture_output=True, timeout=seconds, env={})
        text = re.sub(r"[ \t]+", " ", r.stdout.decode("utf-8", "replace")).strip()
        if r.returncode == 0:
            return text if len(text) > 60 else text + "\n(no text in it: scanned pages or pictures)"
        why = r.stderr.decode("utf-8", "replace").strip().splitlines()[-1:]
    except subprocess.TimeoutExpired:
        why = ["it took too long"]
    return f"(a PDF that could not be read: {' '.join(why)[:200]}. Look for the same thing as a web page.)"


def _get(url: str) -> httpx.Response:
    from .sources import safe_get
    for n in range(4):                          # the Korean register closes the door on every other visitor
        try:
            return safe_get(url, UA, cap=15_000_000)
        except (httpx.RemoteProtocolError, httpx.ConnectError):
            if n == 3:
                raise
            time.sleep(1 + n)
    raise AssertionError


def fetch(url: str) -> httpx.Response:
    """The page itself. Three official sites show a shell and load the paper afterwards: there, the paper."""
    r = _get(url)
    host = httpx.URL(str(r.url)).host
    if host == "dart.fss.or.kr" and "/dsaf001/" in str(r.url):              # Korea
        m = re.search(r'viewDoc\("(\d+)", "(\d+)", "(\d+)", "(\d+)", "(\d+)", "([^"]*)"', r.text)
        if m:
            return _get("https://dart.fss.or.kr/report/viewer.do?rcpNo={}&dcmNo={}&eleId={}&offset={}&length={}&dtd={}".format(*m.groups()))
    if host == "www.asx.com.au" and "displayAnnouncement" in str(r.url):   # Australia
        m = re.search(r'name="pdfURL"[^>]*value="(https://announcements\.asx\.com\.au/[^"]+)"', r.text)
        if m:
            return _get(m[1])
    m = re.fullmatch(r"https://newsweb\.oslobors\.no/message/(\d+)", str(r.url))                  # Norway
    if m:
        return _get(f"https://api3.oslo.oslobors.no/v1/newsreader/message?messageId={m[1]}")
    return r


_kept: dict[str, tuple[float, str, str]] = {}


def whole(url: str) -> tuple[str, str]:
    """Address and all words of a paper or page, a long report to its last page. The last three are kept for half an hour: whoever looks for one word in it looks for a second."""
    now = time.time()
    hit = _kept.get(url)
    if not hit or now - hit[0] > 1800:
        r = fetch(url)
        if r.content[:1024].lstrip()[:5] == b"%PDF-":
            words = pdf_text(r.content, seconds=60, pages=ALL_PAGES)
        elif r.text.lstrip()[:1] in ("{", "["):
            words = r.text
        else:
            words = _bare(r.text)
        for old in sorted(_kept, key=lambda u: _kept[u][0])[:-2]:
            _kept.pop(old, None)
        hit = _kept[url] = (now, str(r.url), words[:6_000_000])
    return hit[1], hit[2]


def _bare(page: str) -> str:
    """Every word on the page: what a reader for articles leaves out (tables, notes) is what is looked for here."""
    page = re.sub(r"(?is)<(script|style|noscript)\b.*?</\1\s*>", " ", page)
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", page)).split())


def text(url: str) -> str:
    """Only the words of a paper or page."""
    r = fetch(url)
    if r.content[:1024].lstrip()[:5] == b"%PDF-":
        return pdf_text(r.content)
    if r.text.lstrip()[:1] in ("{", "["):
        return r.text
    import trafilatura
    return trafilatura.extract(r.text) or ""


_CURLY = str.maketrans({"\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"', "\u2010": "-", "\u2011": "-", "\u2013": "-", "\u2014": "-", "\xa0": " "})        # one sign for one sign: places stay the same


def passages(text: str, find: str, start: int = 0, room: int = 9000, around: int = 450) -> str:
    """The places in a long paper where these words stand, with what is written around them. Until 28 December 2026 a scout could only turn pages: one looked for a paragraph in 1.2 million characters."""
    plain, wanted = text.translate(_CURLY), [" ".join(w.translate(_CURLY).split()) for w in re.split(r"[|;\n]", find)]
    wanted = [w.strip("\"' ") for w in wanted if len(w.strip("\"' ")) > 1][:8]
    if not wanted:
        return "find: give the words you are looking for, several separated by |"
    hits: list[int] = []
    told = []
    for w in wanted:
        parts = [re.escape(x) for x in w.split()]
        at = [m.start() for m in re.finditer(r"\W{1,3}".join(parts), plain, re.I)]
        how = ""
        if not at and len(parts) > 1:                     # not word for word: all of them close together
            first = max(parts, key=len)
            at = [m.start() for m in re.finditer(first, plain, re.I) if all(re.search(x, plain[max(m.start() - 300, 0):m.start() + 300], re.I) for x in parts)]
            how = " (not word for word, but all of its words close together)"
        told.append(f"'{w}': {len(at)} time{'s' if len(at) != 1 else ''}{how if at else ''}")
        hits += at
    head = f"{len(text):,} characters. " + "; ".join(told)
    todo = sorted(h for h in set(hits) if h >= start)
    if not todo:
        return head + (". Try a shorter or another word for the same thing." if not hits else f". None from {start} on.")
    spans: list[list[int]] = []
    for h in todo:
        a, b = max(h - around, 0), min(h + around, len(text))
        if spans and a <= spans[-1][1]:
            spans[-1][1] = b
        else:
            spans.append([a, b])
    out, used, end = [], 0, 0
    for a, b in spans:
        end = min(b, a + room - used)
        out.append(f"[at {a}] ...{text[a:end].strip()}...")
        used += end - a
        if used >= room - 200:
            break
    rest = [h for h in todo if h >= end]
    return head + "\n\n" + "\n\n".join(out) + (f"\n\n[more places: call again with the same words and start={rest[0]}]" if rest else "")

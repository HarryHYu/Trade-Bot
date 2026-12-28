"""First-hand papers as text. Until 28 December 2026 whoever opened a PDF got its raw bytes, and three official sites answered with an empty shell: "go to where it is written down first" was asked of the
scouts and could not be done, since company notices, court papers, tenders and price lists are PDFs nearly everywhere."""
from __future__ import annotations

import re
import subprocess
import sys
import time

import httpx

UA = {"User-Agent": "Mozilla/5.0 (tradebot research)"}
PAGES = 40
# In a process of its own, with an end to its time and memory: anybody can have written this file.
_READER = f"""
import io, resource, sys
resource.setrlimit(resource.RLIMIT_AS, (1500 * 2**20,) * 2)
import pypdf
r = pypdf.PdfReader(io.BytesIO(sys.stdin.buffer.read()))
if r.is_encrypted: r.decrypt("")
n = len(r.pages)
out = [f"[PDF, {{n}} pages{{', the first {PAGES} read' if n > {PAGES} else ''}}]"]
for p in r.pages[:{PAGES}]:
    out.append(p.extract_text() or "")
sys.stdout.buffer.write("\\n".join(out).encode("utf-8", "replace"))
"""


def pdf_text(data: bytes, seconds: float = 30) -> str:
    try:
        r = subprocess.run([sys.executable, "-I", "-c", _READER], input=data, capture_output=True, timeout=seconds, env={})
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


def text(url: str) -> str:
    """Only the words of a paper or page."""
    r = fetch(url)
    if r.content[:1024].lstrip()[:5] == b"%PDF-":
        return pdf_text(r.content)
    if r.text.lstrip()[:1] in ("{", "["):
        return r.text
    import trafilatura
    return trafilatura.extract(r.text) or ""

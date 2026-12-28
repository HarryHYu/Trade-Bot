"""Builds knowledge/who_hangs_on_whom.json out of the SEC's "Financial Statement and Notes" files: which American-listed company gets how much of its sales from which named customer.
Run it by hand once a month or a quarter, on a machine with 2 GB of free disk:  python scripts/customers_table.py 2026_11 2026_10 ...  (one file a month, about 300 MB, nothing of it is kept)
Without arguments it only rebuilds the table from the extracts in the work folder. Names are typed by the companies themselves into their machine-readable reports, so they need the lists below."""
from __future__ import annotations

import collections
import csv
import io
import json
import os
import re
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

UA = {"User-Agent": "tradebot research"}
WORK = Path(os.environ.get("CUSTOMERS_WORK", Path(tempfile.gettempdir()) / "customers"))
OUT = Path(__file__).resolve().parents[1] / "knowledge" / "who_hangs_on_whom.json"
FILE = "https://www.sec.gov/files/dera/data/financial-statement-notes-data-sets/{}_notes.zip"
LEAST = 0.15                      # below that the customer's trouble is not the company's
# What is no name of anybody: "Customer A", kinds of buyers, countries, words that stand in every headline.
NOBODY = re.compile(r"customer|cutomer|purchaser|payer|agencies of|defense (?:primary )?contractor|real estate investment trust|consummation|^top ?\d|^additional|vendor|sup+l+ier|payou?r|distributor|client|counterpart|tenant|partner|charterer|lender|developer|entit|homebuilder|holding companies|developers|other|total|major|largest|\btop\b|third.?part|individual|concentration|licensee|"
                    r"manufactur|party|wholesaler|reseller|lessee|borrower|segment|provider|insur|commercial|medicaid|medicare|patient|processor|issuer|channel|domestic|foreign|related|affiliat|consumer|platform|product|operator|buyer|dealer|government sources|"
                    r"revenue|sales$|sources$|agreement|program|services sector|market|subscription|^project |combined|specialty pharmacy$|^(?:company|company [a-z]\b.*|carrier one|subsidiary one|automotive.*|enterprises|medical|men|women|williams|target|cardinal|apa|prevail|ignite|booking|ensign|lear|cms|qid|claro|desmet|"
                    r"educational services|e ?commerce|rail ?road|state|local small.*|managed care|naming rights|population health.*|residential.*|security integration.*|state (?:and|correctional).*|step.*|supply and.*|truckload.*|multi.*|microwave.*|group purchasing.*|stadium.*|pre k|"
                    r"light passenger.*|international|two .*|three .*|four .*|one .*|bloomberg.*|family and.*|federal (?:gov|corr).*|u\.? ?s\.? (?:gov|fed|market).*|united states (?:gov|fed).*|government.*|eu based.*|commodity.*|fintech.*|transaero|oakwood|sinclair.*|classic custom|horizon power.*|waterworks|sde|nxc|msc|adm|woodward|ranor|stadco.*|husky technologies|ferguson home|isabella pearl.*|s and p500 bank|wal mart stores inc and the kroger)$|^.{1,2}$", re.I)
SAME = {"SK Hynix": ["SK Hynix"], "Walmart": ["Walmart", "Wal Mart", "Walmart Sams Club", "Walmart And Subsidiaries", "Walmart Inc. Member"], "Amazon": ["Amazon", "Amazoncom", "Amazon.com"], "McKesson": ["Mc Kesson", "Mckesson", "McKesson", "Mckesson Specialty Care Distribution"],
        "Cencora": ["Cencora", "Amerisource Bergen", "Cencora Incorporation", "ASD Specialty Healthcare"], "RTX": ["RTX", "Rtx", "Raytheon", "Rtx Raytheon", "Raytheon Technologies"], "Maersk": ["MAERSK", "Maersk", "Maersk Line AS"], "Hapag-Lloyd": ["HAPAGLLOYD", "Hapag Lloyd"],
        "CMA CGM": ["CMACGM"], "FedEx": ["Fed Ex", "Federal Express"], "T-Mobile": ["T Mobile"], "Exxon Mobil": ["Exxon Mobil", "Exxon Mobil Corporation Exxon Mobil"], "Shell": ["Shell", "Royal Dutch Shell", "Shell Trading US"], "BP": ["British Petroleum", "BP America"],
        "General Motors": ["General Motors"], "Ford": ["Ford", "Ford Motor"], "Toyota": ["Toyota", "Toyota Motor"], "Home Depot": ["Home Depot", "The Home Depot"], "Kroger": ["The Kroger", "Kroger"], "McDonald's": ["Mcdonalds", "Mc Donalds"], "Lowe's": ["Lowes"], "AT&T": ["ATT", "AT And T Mobility", "At T"],
        "Google": ["Google", "Google Services Agreement"], "Gilead": ["Gilead", "Gilead Sciences"], "Genentech": ["Genentech", "Genentech Inc And Roche"], "AstraZeneca": ["Astra Zeneca Ab"], "Phillips 66": ["Phillips66", "Phillips Sixty Six"], "Equinor": ["Equinor", "Equinor Asa"],
        "UnitedHealth": ["United Health Care", "United Healthcare"], "Verizon": ["Verizon Communications", "Verizon Wireless", "Verizon"], "DaVita": ["Da Vita"], "Chick-fil-A": ["Chick Fil A"], "PepsiCo": ["Pepsico"], "Coca-Cola": ["Coca Cola"], "HP": ["Hewlettpackard", "HP"], "Dell": ["Dell"],
        "Safran": ["SAFRAN"], "Paccar": ["PACCAR"], "Mattress Firm": ["Matress Firm"], "StoneX": ["Stone X"], "Indivior": ["Indivior", "Indivor"], "Norwegian Cruise Line": ["Norwegian Cruise Lines"], "Royal Caribbean": ["Royal Caribbean Cruise Lines"], "Eli Lilly": ["Lilly", "Eli Lilly"], "BlackRock": ["Blackrock"]}
TAIL = re.compile(r"\s+(inc|corp|corporation|company|co|ltd|limited|llc|l\.? ?p\.?|plc|n\.? ?v\.?|s\.? ?a\.?|group|holdings?|stores|incorporated|and subsidiaries|ag|se)\.?$", re.I)


def extract(month: str) -> None:
    csv.field_size_limit(10**9)
    with tempfile.NamedTemporaryFile(dir=WORK) as f:
        with urllib.request.urlopen(urllib.request.Request(FILE.format(month), headers=UA), timeout=120) as r:
            while (b := r.read(1 << 20)):
                f.write(b)
        f.flush()
        z = zipfile.ZipFile(f.name)
        table = lambda n: csv.DictReader(io.TextIOWrapper(z.open(next(x for x in z.namelist() if x.endswith(n))), "utf-8", errors="replace"), delimiter="\t", quoting=csv.QUOTE_NONE)
        rows = [r for r in table("num.tsv") if r["tag"] in ("ConcentrationRiskPercentage1", "ConcentrationRiskPercentage")]
        want = {r["dimh"] for r in rows}
        dims, subs = {r["dimhash"]: r["segments"] for r in table("dim.tsv") if r["dimhash"] in want}, {r["adsh"]: r for r in table("sub.tsv")}
        (WORK / f"{month}.json").write_text(json.dumps([dict(cik=subs[r["adsh"]]["cik"], name=subs[r["adsh"]]["name"], form=subs[r["adsh"]]["form"], filed=subs[r["adsh"]]["filed"], day=r["ddate"], q=r["qtrs"], v=r["value"], seg=dims.get(r["dimh"], ""))
                                                       for r in rows if r["adsh"] in subs and "MajorCustomers=" in dims.get(r["dimh"], "")]))


def plain(member: str) -> str:
    """'WalMartStoresInc' -> 'Wal Mart'."""
    n = re.sub(r"\s+", " ", re.sub(r"(?<=[a-z0-9.])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])", " ", member)).strip(" .,")
    while (m := TAIL.sub("", n)) != n and len(m) > 2:
        n = m.strip(" .,")
    return n


def build() -> dict:
    tick: dict[str, str] = {}
    for r in json.load(urllib.request.urlopen(urllib.request.Request("https://www.sec.gov/files/company_tickers.json", headers=UA), timeout=60)).values():
        tick.setdefault(str(r["cik_str"]), r["ticker"])
    last: dict[tuple[str, str], tuple] = {}
    for f in sorted(WORK.glob("20*.json")):
        for r in json.loads(f.read_text()):
            part = dict(x.split("=", 1) for x in r["seg"].split(";") if "=" in x)
            if set(part) - {"ConcentrationRiskByBenchmark", "ConcentrationRiskByType", "MajorCustomers"}:            # of one segment, product, country or daughter only
                continue
            if re.search("supplier", part.get("ConcentrationRiskByType", ""), re.I) or "Volume" in part.get("ConcentrationRiskByBenchmark", ""):          # Apple is Ingram Micro's supplier
                continue
            if not part.get("MajorCustomers") or not re.search("sales|revenue", part.get("ConcentrationRiskByBenchmark", ""), re.I) or not 0 < float(r["v"] or 0) <= 1:
                continue
            key, new = (r["cik"], part["MajorCustomers"]), (r["filed"], r["day"], int(r["q"] or 0), float(r["v"]), r["name"])
            last[key] = max(last.get(key, new), new)
    first = {v: k for k, vs in SAME.items() for v in vs}
    newest = max(x[1] for x in last.values())
    old = str(int(newest[:4]) - 1) + newest[4:]
    out: dict[str, dict] = collections.defaultdict(dict)
    for (cik, member), (filed, day, q, share, who) in last.items():
        name = plain(member)
        if cik in tick and share >= LEAST and day >= old and (name in first or not NOBODY.search(name)):
            seat = out[first.get(name, name)]
            if tick[cik] not in seat or seat[tick[cik]][1] < day:
                seat[tick[cik]] = [round(share * 100, 1), day, " ".join(w.capitalize() if w.isupper() and len(w) > 3 else w for w in who.split())]
    a, b = out.get("McKesson", {}).get("ADCT"), out.get("Cencora", {}).get("ADCT")
    if a and b and a[0] == 40.0 and b[0] == 36.0:            # the company mixed the two up in its own file for the machines (September 2026); its report says it the other way round
        a[0], b[0] = b[0], a[0]
    return dict(sorted(out.items()))


if __name__ == "__main__":
    WORK.mkdir(parents=True, exist_ok=True)
    for m in sys.argv[1:]:
        extract(m)
    t = build()
    OUT.write_text("{\n" + ",\n".join(f"{json.dumps(k, ensure_ascii=False)}: {json.dumps(v, ensure_ascii=False)}" for k, v in t.items()) + "\n}\n")
    print(len(t), "customers,", len({x for v in t.values() for x in v}), "companies")

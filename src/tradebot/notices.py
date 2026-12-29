"""What companies had to tell their own stock exchange today, in their own language, first hand: a tool for the explorers, `company_notices`, and `collect`, which brings every notice in by itself.

Until 28 December 2026 the scouts heard of a foreign company only once an English newspaper wrote about it. In twenty-four missions side by side the one worldwide search they had came back empty
95 times out of 98, so that nobody looked outside English news at all, and both the old and the new prompt found the same few stories everybody has. These lists are free and need no key."""
from __future__ import annotations

import csv
import datetime as dt
import hashlib
import html
import io
import json
import logging
import random
import re
import threading
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor
from typing import Any
from zoneinfo import ZoneInfo

from . import papers, pulse

log = logging.getLogger(__name__)
Row = tuple[str, str, str, str]                 # when, company with its symbol where the list has one, title, address

# A title that names a deed: won, sold, stopped, broken, sued, borrowed, licensed, struck off. Such a notice is opened (where a program may open it) and put first; nothing is left out for lacking such a word.
# On the 1,095 notices of 28 December 2026 the list before this one, which knew what goes wrong and little else, marked 199 and passed by Safran's purchase, Viscaria's new shares and every purchase told in Swedish or Finnish.
LOUD = re.compile(r"""^inside information: |default|terminat|cancel|suspen|\bhalt|resum(?:e|ption)|restart|returned to service|delay|postpone|withdr|\bfires?\b|explosion|incident|accident|thermal event|stand-?down|outage|\bshut|stoppage|\bpause|majeure|\bstrike\b|collective.{0,20}agreement|
cyber|hack|data breach|unauthori[sz]ed access|recall|shortage|clos(?:ure|ing) of (?!books|the register)|
contract|\border(?:s|ed)? (?:for|of|from|worth|total|with|value)|(?:record|receives?|secures?|wins?|won|new) (?:\w+ ){0,3}orders?\b|\bwins\b|\bwon\b|\bawarded (?!shares)|\bselected (?:by|as|for)|offtake|(?:signs?|signed|enters?(?: into)?|entering into|entered|executes?|execution of|conditional|binding|definitive|settlement|supply|sales?|framework|new|amended) (?:\w+ ){0,5}agreements?|agrees? to|memorandum of understanding|letter of intent|joint venture|
takeover|take-over|\bbid\b|acqui(?:re|sition|ring)|\bto buy\b|merger|privati[sz]ation|scheme of arrangement|cash (?:\w+ )?offer|(?:partial|general|tender|revised|mandatory|conditional|voluntary) offer|squeeze|exclusiv|strategic review|indicative proposal|update on \w+ proposal|
dispos(?:al|es|ed)|divest|\bs(?:ells?|old|elling)\b|\bsale of|(?:land|asset|completes|proposed|conditional) sale\b|block trade|enforcement|\bpledge|
rights issue|share issue|issu(?:e|es|ance|ing) of (?:\w+ ){0,3}(?:shares|bonds|notes|convertible)|placing|placement|convertible|subscription (?:of|for|agreement)|raises? |capital rais|entitlement offer|share purchase plan|debt financing|credit (?:facilit|line|approval)|bank facilit|loan|(?:debt|finance) facilit|drawdown|financ(?:ing|ial) close|finance update|restructuring|extension of (?:consent|maturity|the maturity)|winding.up|liquidat|insolven|receiver|administrat(?:or|ion) (?:appoint|of)|going.concern|capital re(?:organi[sz]ation|duction)|consolidation of shares|
guidance|forecast|profit (?:warning|alert)|trading.update|expects? |value adjustment|adjustment to .{0,20}results|impair|one-off|write.?(?:down|off)|\bloss(?:es)?\b|
lawsuit|litig|\bcourt\b|arbitrat|settle(?:s|ment)|judge?ment|tribunal|legal proceeding|investigat|\bfined\b|penalt(?:y|ies)\b(?! bench)|sanction|injunction|
audit opinion|(?:change|resignation|removal|appointment) of (?:the )?auditor|qualified opinion|irregular|restate|delay in publication|internal control|
licen[cs]e|approv(?:al|ed|es) (?!of (?:the )?(?:annual|dividend|minutes))|clearance|marketing authori|new drug|clinical|\bphase (?:i|1|2|3)|top-?line|first patient|\bpermit|exercises? (?:contract |of put |put |of the )?option|
odd-lot|share consolidation|retail offer|instal?lment|to carry out|\bbuilds? (?:a|new)\b|conducts \w+ works|new tenant|becomes part of|launched in|(?:new|interim|as) CEO\b|
delist|de-list|listing committee|listing (?:rule|status) breach|rule 13\.24|move to (?:the )?(?:main|first north)|
\b(?:CEO|CFO|chief (?:executive|financial)|managing director|president)\b.{0,60}(?:resign|terminat|step|leav|dismiss|depart|passed away|death|remov)|(?:resign|terminat|step|leav|dismiss|depart|remov)\w*.{0,40}\b(?:CEO|CFO|chief (?:executive|financial)|managing director)\b|
火災|事故|停止|休止|再開|不正|漏えい|漏洩|サイバー|延期|中止|撤退|閉鎖|特別(?:損失|利益)|売却益|売却損|減損|損害|訴訟|判決|和解|提訴|仲裁|リコール|回収|予想の?.{0,6}修正|予想と実績|受注|契約.{0,12}(?:締結|解除|解約|終了|更新)|合意書|基本合意|業務提携|資本提携|公開買付|買収|子会社化|合併|株式(?:の)?(?:取得|売却|譲渡)|
株式の一部売却|持分の譲渡|事業.{0,8}(?:譲渡|譲受|承継)|譲渡方針|異動を伴う|第三者割当|新株予約権.{0,12}(?:発行|行使)|新株式|転換社債|公募|取立不能|行政処分|破産|再生手続|民事再生|債務|返済期日|借入.{0,8}(?:延長|財務)|財務上の特約|調査委員会|第三者委員会|内部統制.{0,20}不備|会計監査人の(?:異動|辞任)|監査法人|意見不表明|限定付|
上場廃止|監理銘柄|特設|ライセンス|承認|治験|第[一二三ⅠⅡⅢ123]+相|主要株主|値上げ|遅延|報道について|合弁|代表取締役の(?:逝去|異動|辞任)|竣工|固定資産.{0,14}(?:譲渡|取得|売却)|
부도|회생|파산|중단|생산재개|영업정지|소송|해지|공급계약|단일판매|화재|횡령|배임|리콜|상장폐지|거래정지|정리매매|상장적격성|조회공시|최대주주변경|유상증자|감자결정|임상|품목허가|투자판단관련주요경영사항|손상|사고|전환사채|신주인수권|교환사채|타법인주식|양수도|합병|회사분할|영업양|의견거절|감사의견|기술이전|라이선스|불성실공시|경영권|벌금|과징금|제재|
유형자산.{0,4}(?:처분|양도|양수|취득)|채무증권발행|채무인수|채무보증|
停工|復工|停產|火災|駭|資安|資通安全|資訊安全|網路攻擊|訴訟|判決|起訴|仲裁|檢調|搜索|終止|解除|違約|虧損|減損|召回|裁罰|罰鍰|訂單|合約|契約|得標|決標|漲價|私募|現金增資|轉換公司債|收購|合併|處分.{0,30}(?:股份|股權|普通股|不動產|土地|廠|大樓)|取得.{0,30}(?:股份|股權|普通股|土地|廠)|新藥|臨床|許可|授權|適應症|下市|停止買賣|重編|財務預測|減資|澄清|破產|重整|債權|
konkurs|rekonstruktion|\bbrann?d?\b|driftsst|\bstans\b|stopp|streik|strejk|olycka|ulykke|försen|forsink|nedskriv|søksmål|retssag|stämning|domstol|tvist|vinstvarning|resultatvarsel|prognos|nedjuster|opjuster|oppjuster|\border\b|ordre\b|rekordordr|\bkontrakt|\bavtal|\baftale|vinner |tildel|tilldel|offertvinder|
förvärv|avyttr|säljer|sålt|oppkjøp|opkøb|kjøper|køber|selger|sælger|frasalg|\bbud\b|budpliktig|nyemission|emisjon|riktad |förtidsinlös|\bpant|godkänn|godkjen|godkend|tillstånd|tillatelse|tilladelse|licens|lisens|avnoter|afnoter|listbyte|\brevisor|uppsägning|opsigelse|lämnar in|lämnat in|cyberangr|dataintrång|bygger|rakentaa|utför|
sopimu|tilauks|tilauksen|kaupa[nt]|ostaa|ostanut|\bmyy|yrityso|ostotarjo|osakean|konkurss|saneerau|tulipalo|onnettomuu|\blakko|seisok|tulosvaroit|tulosennust|ohjeistu|täsmentää|oikeudenkäy|tuomio|\blupa|hyväksy|alaskirjau|muutosneuvot|irtisano|vahvistaa omistustaan|sisäpiiritieto|
recupera[cç][aã]o|paralisa|inc[eê]ndio|acidente|greve|rescis|judicial|arbitra|investiga|multa|renegocia|alongamento|inadimpl|aquisi|aliena|\bOPA\b|emiss[aã]o|proje[cç][oõ]es|benef[ií]cio|contrato|
retard|sauvegarde|redressement|incendie|grève|litige|avertissement|cession|c[eè]de(?:nt)? |contrat|acqui[eè]r|acquisition|acquérir|offre publique|retrait obligatoire|augmentation de capital|r[ée]duction du capital(?!.*annulation)|obligations? (?:convertibles|simples)|tirage|financement|cr[ée]dit (?!agricole)|accord\b|n[ée]gociations|alliance|ajustement|radiation|regroupement|opérations de l'émetteur""".replace("\n", ""), re.I)
# What every company files every day whatever happens.
DULL = re.compile(r"""buy.?back|repurchase|own (?:ordinary )?shares|treasury|voting rights|net asset value|\bNAV\b|holding\(s\)|major holding|PDMR|managers.? transaction|block listing|^form 8|appendix [23]|director.?s interest|next day disclosure|
monthly return|notification of cessation|application for quotation|proxy form|notice of (?:agm|annual)|list of directors|\betf|\bfunds?\b|exchange traded|prospectus|base rate|coupon|MINIS|financial calendar|goldman sachs|shareholding disclosure|shareholder disclosure|chapter 9, section|pre-stabilisation|\bEQS-(?:AFR|PVR|CMS)|interests? in shares|
自己株式|日々の開示|投信|運用会社|株主総会|定款|役員|人事|ストック|譲渡制限|基準価額|支配株主|
임원|대량보유|자기주식|자사주|주주총회|발행실적|투자설명서|기업설명회|일괄신고|상장지수|집합투자|펀드|신탁|유동화|기준가|주식명의개서|
董事|發言人|股東|庫藏股|除息|會計師|基金|egne aksjer|egna aktier|återköp av .{0,30}akti|aktieåterköp|har återköpt|takaisinost|endurkaup|arvopaperimarkkinalain|aktietilbagek|tilbakekj|flagg|substansv[aä]rde|investeringsforening|afdeling|a[cç][oõ]es pr[oó]prias|assembleia|calend[aá]rio|droits de vote|rachat|actions propres|d[eé]clarations? hebdo|
published by the issuer in the chinese section|corporate communications|non-registered|poll results|documents? on display|distribution (?:timetable|announcement)|estimated distribution|dividend/distribution|unquoted securities|
section 708A|expiry of listed options|discharging managerial|nomination (?:board|committee)|dates (?:for|of) .{0,40}reports?|johdon liiketoimet|nimitystoimikun|omien osakkeiden|eigin br[eé]f|fj[aá]rhagsdagatal|egna stamaktier|rentekupon|
prepayments?\b|indfrielser|kuponrente|breakdown of debtors|disclosure of transactions on shares|droit de votes|despatch of circular|dealings under rule 22|
(?:召開|舉辦|參加|舉行).{0,30}法.{1,9}(?:說明會|說會)|(?:召開|舉辦|參加|舉行).{0,30}法說會|
배당락|자산양도등의등록|동일인등출자""".replace("\n", ""), re.I)
_kept: dict[str, tuple[float, list[Row]]] = {}
_gb_past: dict[dt.date, list[Row]] = {}
_locks: dict[str, threading.Lock] = {}


def _dull(title: str) -> bool:
    """Taiwan's rows carry the text behind the headline, and nearly every text there names the board of directors or the shareholders: 73 of 169 notices of 28 December 2026 fell out for that."""
    return bool(DULL.search(title.split(" | ")[0]))


def _day(back: int = 0) -> dt.date:
    return dt.datetime.now(dt.UTC).date() - dt.timedelta(days=back)


def _japan(days: int) -> list[Row]:
    out, odd = [], None
    for d in range(days):
        for x in pulse._get(f"https://webapi.yanoshin.jp/webapi/tdnet/list/{_day(d):%Y%m%d}.json", limit=1500).json().get("items") or []:
            try:
                t = x if "pubdate" in x else next((v for v in x.values() if isinstance(v, dict)), x)      # since 28 December 2026 without the wrapping "Tdnet", and the whole country was silent
                out.append((t["pubdate"][:16], f"{t['company_name']} {t['company_code'][:4]}.T", t["title"], t["document_url"].split("?")[-1]))
            except (KeyError, TypeError, AttributeError):
                odd = x
    if odd is not None:
        log.warning("Japan's list has a line of another form, %s read: %.200s", len(out), odd)
        if not out:
            raise LookupError("no line of Japan's list can be read")
    return out


def _korea(days: int) -> list[Row]:
    import feedparser                              # the last fifty only: a busy day turns them over in an hour or two
    return [(e.get("published", "")[5:22], re.sub(r"^\((.)[^)]*\)", lambda m: {"유": "[KOSPI] ", "코": "[KOSDAQ] "}.get(m[1], ""), e.title).split(" - ")[0], e.title.split(" - ", 1)[-1], e.link)
            for e in feedparser.parse(pulse._get("https://dart.fss.or.kr/api/todayRSS.xml").text).entries]


def _taiwan(days: int) -> list[Row]:
    out, failed = [], []
    for url, ending in (("https://openapi.twse.com.tw/v1/opendata/t187ap04_L", ".TW"), ("https://www.tpex.org.tw/openapi/v1/mopsfin_t187ap04_O", ".TWO")):
        try:
            listed = pulse._get(url).json()
        except Exception as e:                       # two exchanges: when one does not answer the other still counts
            failed.append(e)
            continue
        for x in listed:
            x = {k.strip(): v for k, v in x.items()}
            code, name = x.get("公司代號") or x.get("SecuritiesCompanyCode", ""), x.get("公司名稱") or x.get("CompanyName", "")
            out.append((x.get("發言日期", ""), f"{name} {code}{ending}", f"{x.get('主旨', '')} | {x.get('說明', '')[:6000]}", url))
    if len(failed) == 2:
        raise failed[0]
    return out


# Taiwan's list brings the whole paper, but as a form that begins with the day, the company's own name and "not applicable". Of 222 papers of 28 December 2026 the first 90 signs said in hardly one what had happened.
_FORM_NOISE = re.compile("事實發生日|^公司名稱|與公司關係|相互持股比例|董事會.{0,8}日期|核決日期|同意日期|訊息日期|變動日期|會計師|估價|經紀|關係人|異議|媒體名稱|案號|每股淨值|營運模式|過去一年|其他應?敘明事項|^迄目前為止，依")
_FORM_EMPTY = re.compile(r"(?:[(（]\d+[)）]|[\s、，。.;；:：/-]|無此情形|無|不適用|否|是|本公司|N/?A)*", re.I)
_FORM_FIRST = re.compile("緣由|原因|原委|經過|過程|內容|訊息|影響|總金額|主旨")


def brief(title: str) -> str:
    """Headline | what the form says, without its empty boxes: why first, then how much. Anything that is no such form stays as it is."""
    head, bar, tail = title.partition(" | ")
    if not bar:
        return title
    east = lambda t: " ".join(re.sub(r"(?<=[^\x00-\x7f])\s*\n\s*(?=[^\x00-\x7f])", "", t.strip()).split())       # its lines are broken anywhere, in the middle of a name too
    boxes = [(east(a), east(b)) for a, colon, b in (re.split("([:：])", x, maxsplit=1) for x in re.split(r"(?:^|\n)\s*\d{1,2}\.(?!\d)", tail) if re.search("[:：]", x)) if colon]
    kept = sorted(((re.split("[(（]", a)[0][:16], b) for a, b in boxes if not _FORM_NOISE.search(a) and not _FORM_EMPTY.fullmatch(b)), key=lambda x: not _FORM_FIRST.search(x[0]))
    return f"{east(head)} | {'; '.join(f'{a}: {b[:200]}' for a, b in kept)[:700] or east(tail)[:350]}"


def _id(r: Row) -> str:
    """The number a notice is known by. What was added to the lists on 29 December 2026 (Taiwan's whole paper, the Nordic mark, the French symbol) is no part of it: on 28 December 60 French notices came in twice, because their address was written another way from the afternoon on."""
    head, bar, tail = r[2].removeprefix("inside information: ").partition(" | ")
    return hashlib.sha1("|".join((re.sub(r" [A-Z0-9]+\.PA (?=\([^()]*\)$)", " ", r[1]), head + bar + tail[:350], r[3])).encode()).hexdigest()[:24]


def _hongkong(days: int) -> list[Row]:
    out = []
    for x in pulse._get(f"https://www1.hkexnews.hk/ncms/json/eds/lcisehk{1 if days < 2 else 7}relsde_1.json").json()["newsInfoLst"]:
        who = (x.get("stock") or [{}])[0]
        kind = re.sub(r"^Announcements and Notices - ", "", x.get("sTxt") or "")
        out.append((x.get("relTime", ""), f"{who.get('sn', '')} {who.get('sc', '').lstrip('0').zfill(4)}.HK", f"{x.get('title', '')} {kind}", "https://www1.hkexnews.hk" + x.get("webPath", "")))
    return out


def _australia(days: int) -> list[Row]:
    out = []
    for page in ("todayAnns", "prevBusDayAnns")[:max(1, min(days, 2))]:
        for row in re.findall(r"<tr[^>]*>(.*?)</tr>", pulse._get(f"https://www.asx.com.au/asx/v2/statistics/{page}.do").text, re.S):
            cells = [" ".join(html.unescape(re.sub(r"<[^>]+>", " ", c)).split()) for c in re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)]
            link = re.search(r'href="([^"]+)"', row)
            if len(cells) >= 4 and link:
                hot = "price sensitive: " if "img" in row.split("</td>")[2] else ""
                out.append((cells[1], f"{cells[0]}.AX", hot + re.sub(r"\s*(?:\d+ pages?|PDF|<?!?--|-->).*$", "", cells[3]), "https://www.asx.com.au" + html.unescape(link[1]) if link[1].startswith("/") else link[1]))
    return out


def _norway(days: int) -> list[Row]:
    rows = pulse._get("https://api3.oslo.oslobors.no/v1/newsreader/list", category="", issuer="", fromDate=f"{_day(days):%Y-%m-%d}", toDate=f"{_day():%Y-%m-%d}", market="", messageTitle="").json()["data"]["messages"]
    return [(x["publishedTime"][:16], f"{x['issuerName']} {x['issuerSign']}.OL", x["title"], f"https://newsweb.oslobors.no/message/{x['messageId']}") for x in rows]


def _nordic(days: int) -> list[Row]:
    text = pulse._get("https://api.news.eu.nasdaq.com/news/query.action", type="json", showAttachments="true", showCnsSpecific="true", showCompany="true", countResults="false", freeText="", company="", market="",
                      cnscategory="", fromDate="", toDate="", globalGroup="exchangeNotice", globalName="NordicMainMarkets", displayLanguage="en", language="", timeZone="CET", dateMask="yyyy-MM-dd HH:mm:ss",
                      limit=100 * min(max(days, 1), 4), start=0, dir="DESC").text
    inside = lambda x: "inside information: " if x.get("cnsCategory") == "Inside information" and not re.match(r"\W*(?:inside information|sisäpiiritieto|insiderinformation)", x.get("headline", ""), re.I) else ""      # the company's own word that it moves the price: 25 of 200
    return [(x.get("published", "")[:16], f"{x.get('company', '')} [{x.get('market', '').replace('Main Market, ', '')}]", inside(x) + x.get("headline", ""), x.get("messageUrl", ""))
            for x in json.loads(text)["results"]["item"]]


def _britain(days: int) -> list[Row]:
    out = []
    for d in range(days):
        day, whole = _day(d), True
        if d and day in _gb_past:                      # a day that is over does not change
            out += _gb_past[day]
            continue
        page = f"today-announcements/{day:%Y-%m-%d}" if d else "today-announcements"
        found: list[Row] = []
        for n in range(1, 31):                         # fifty to a page, the newest first: 81 of the 329 of 23 December 2026 came at 7:00 sharp
            before = len(found)
            try:
                text = pulse._get(f"https://www.investegate.co.uk/{page}" + (f"?page={n}" if n > 1 else "")).text
            except Exception as e:
                if n == 1:
                    raise
                log.warning("London, page %s: %s; the pages before it count", n, type(e).__name__)
                whole = False
                break
            for row in re.findall(r"<tr[^>]*>(.*?)</tr>", text, re.S):
                cells = [" ".join(html.unescape(re.sub(r"<[^>]+>", " ", c)).split()) for c in re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)]
                link = re.search(r'class="announcement-link" href="([^"]+)"', row)
                if link and len(cells) >= 4:
                    found.append((cells[0], re.sub(r"\((\w+)\)$", r"\1.L", cells[2]), cells[3], link[1]))
            if len(found) - before < 50:
                break
        if d and whole and (found or day.weekday() > 4):      # a page without a line on a weekday may be the site's trouble: asked again
            _gb_past[day] = found
        out += found
    return out


def _brazil(days: int) -> list[Row]:
    start, out = _day(days + 2), []                  # it is put out once a night
    for year in sorted({start.year, _day().year}):   # one file a year: in the first days of January the last ones of December are in the old file, and the new one may not exist yet
        try:
            z = zipfile.ZipFile(io.BytesIO(pulse._get(f"https://dados.cvm.gov.br/dados/CIA_ABERTA/DOC/IPE/DADOS/ipe_cia_aberta_{year}.zip").content))
        except Exception:
            if year == start.year:
                raise
            log.info("Brazil has no file for %s yet", year)
            continue
        with z.open(z.namelist()[0]) as f:
            out += [(x["Data_Entrega"], x["Nome_Companhia"], f"{x['Categoria']}: {x['Assunto']}", x["Link_Download"]) for x in csv.DictReader(io.TextIOWrapper(f, "latin-1"), delimiter=";")
                    if x["Data_Entrega"] >= f"{start:%Y-%m-%d}" and x["Categoria"] in ("Fato Relevante", "Comunicado ao Mercado")]
    return out


def _france(days: int) -> list[Row]:
    rows = pulse._get("https://www.info-financiere.gouv.fr/api/explore/v2.1/catalog/datasets/flux-amf-new-prod/records", limit=100, order_by="uin_dat_amf desc",
                      where=f'uin_dat_amf >= "{_day(max(days, 6)):%Y-%m-%d}"').json()["results"]   # the ministry's copy runs days behind around holidays
    symbol = lambda x: f" {t}.PA" if re.fullmatch(r"(?!9+$)[A-Z0-9]{1,6}", t := x.get("identificationsociete_iso_code_tkr_iso_cd_tkr") or "") else ""
    return [(x["uin_dat_amf"][:16], f"{x['identificationsociete_iso_nom_soc']}{symbol(x)} ({x.get('identificationsociete_iso_cd_isi') or ''})", x["informationdeposee_inf_tit_inf"] or "",
             x.get("url_de_recuperation") or "https://www.info-financiere.gouv.fr/") for x in rows]


BOARDS = {"JP": _japan, "KR": _korea, "TW": _taiwan, "HK": _hongkong, "AU": _australia, "NO": _norway, "NORDIC": _nordic, "GB": _britain, "BR": _brazil, "FR": _france}
_AT = {"JP": ["https://webapi.yanoshin.jp/webapi/tdnet/list/"], "KR": ["https://dart.fss.or.kr/api/todayRSS.xml"], "TW": ["https://openapi.twse.com.tw/v1/opendata/", "https://www.tpex.org.tw/openapi/v1/"],
       "HK": ["https://www1.hkexnews.hk/ncms/json/eds/"], "AU": ["https://www.asx.com.au/asx/v2/"], "NO": ["https://api3.oslo.oslobors.no/v1/"], "NORDIC": ["https://api.news.eu.nasdaq.com/news/"],
       "GB": ["https://www.investegate.co.uk/today-announcements"], "BR": ["https://dados.cvm.gov.br/dados/"], "FR": ["https://www.info-financiere.gouv.fr/api/"]}


def barred(board: str) -> str:
    """Why this list may not be read by a program, or ""."""
    from .sources import closed
    whys = [closed(url) for url in _AT[board]]
    return whys[0] if all(whys) else ""


SLOW = {"BR": 21600}                             # one file for the whole year, put out once a night: it was loaded 96 times a day
_ALSO = {"SE": "NORDIC", "DK": "NORDIC", "FI": "NORDIC", "IS": "NORDIC", "UK": "GB", "CN": "HK"}


def rows(country: str, days: int = 2, age: float = 900) -> list[Row]:
    """Kept for a quarter of an hour: six scouts may ask for the same list at once."""
    key, age = f"{country}{days}", max(age, SLOW.get(country, 0))
    with _locks.setdefault(key, threading.Lock()):        # one asks, the others wait for the answer; a board that hangs holds up nobody else
        hit = _kept.get(key)
        if not hit or time.time() - hit[0] > age:
            hit = _kept[key] = (time.time(), BOARDS[country](days))
        return hit[1]


def _filed(board: str, want: list[str], days: int) -> list[Row]:
    """What the desk has kept of this list since it brings every notice in by itself: the lists begin anew every morning (Korea, Taiwan) or end after some hundred lines (Hong Kong, the Nordics).
    With words the papers that were opened are searched as well, not only the headlines."""
    from sqlalchemy import or_

    from .db import Item, select, session, utcnow
    ask = select(Item.title, Item.url, Item.published_at, Item.observed_at, Item.meta, Item.text).where(Item.source == f"notices/{board}", Item.observed_at >= utcnow() - dt.timedelta(days=days))
    if want:                                    # the database knows small and capital letters of English only
        forms = {f for w in want for f in (w, w.lower(), w.upper(), w.capitalize())}
        ask = ask.where(or_(*(x.icontains(w, autoescape=True) for w in forms for x in (Item.title, Item.text))))
    with session() as db:
        found = db.execute(ask.order_by(Item.id.desc()).limit(600)).all()
    out = []
    for title, url, published, observed, meta, text in found:
        who = (meta or {}).get("company") or ""
        title = (title or "").removeprefix(f"{who}: ")
        inside = next((m for w in want if w.lower() not in f"{who} {title}".lower() and (m := re.search(re.escape(w), text or "", re.I))), None)
        if inside:                                       # the word stands in the paper, not in its headline: show where
            title += f" [in the paper: ...{' '.join(text[max(inside.start() - 80, 0):inside.end() + 120].split())}...]"
        out.append((f"{(published or observed).replace(tzinfo=dt.UTC).astimezone(ZoneInfo(HOME.get(board) or ZONES[board])):%Y-%m-%d}", who, title, url or ""))
    return out


def company_notices(country: str, words: str = "", days: int = 2) -> str:
    from .sources import closed
    at = _ALSO.get(country.upper().strip(), country.upper().strip())
    if at not in BOARDS:
        return f"No list for {country}. There are: {', '.join(b for b in BOARDS if not barred(b))} (NORDIC: Sweden, Denmark, Finland, Iceland). For other countries: news_search with country."
    days, shut = min(max(int(days or 2), 1), 30), ""
    try:
        if no := barred(at):
            live, shut = [], f"the exchange of {at} does not let programs read its list ({no}): only what is on file from before. Use news_search with country. "
        else:
            live = rows(at, min(days, 5))
    except Exception as e:
        log.info("notices of %s failed: %s", at, e)
        live, shut = [], f"the list of {at} does not answer now ({type(e).__name__}): that is no sign that nothing happened. "
    want = [w for w in re.split(r"[,;]\s*|\s+OR\s+", words.strip()) if w]
    kept = [r for r in live if any(w.lower() in f"{r[1]} {r[2]}".lower() for w in want)] if want else [r for r in live if not _dull(r[2])]
    kept = [(*r[:2], brief(r[2]), r[3]) for r in kept] if at == "TW" else kept
    seen = {(r[1], " ".join(r[2].split())[:80]) for r in kept}
    try:
        filed = [r for r in _filed(at, want, days) if (r[1], " ".join(r[2].split(" [in the paper: ")[0].split())[:80]) not in seen]
    except Exception as e:
        log.warning("notices on file for %s: %s", at, e)
        filed, shut = [], shut + "The desk's own file could not be read now, so older days are missing. "
    if not live and not filed:
        return shut + (f"Nothing on file with {' or '.join(want)} either. " if want and shut else "") + ("" if shut else f"{at}: the list is empty at this hour (some begin anew every morning) and nothing "
                       f"{'with ' + ' or '.join(want) + ' ' if want else ''}is on file from the last {days} day(s). That is no sign that nothing happened.") + " Try another country, or news_search with country."
    ages = [w for r in live if (w := when(at, r[0]))]
    reach = f" (back to {min(ages):%d %b %H:%M} UTC)" if ages else ""
    head = shut + (f"{at}: {len(live)} notices on the list{reach}, {len(kept)} " + (f"with {' or '.join(want)}" if want else "left after the daily routine (share counts, buy-backs, fund prices); those with something in them first")
                   + (f"; {len(filed)} older ones on the desk's file" if filed else ""))
    loud = lambda r: not LOUD.search(r[2].split(" | ")[0])
    # Six scouts who are shown the same list from the top all come back with its first line (4 of 12 on 28 December): each gets it in an order of its own.
    kept = sorted(random.sample(kept, len(kept)), key=loud) + (filed if want else sorted(random.sample(filed, len(filed)), key=loud))
    if any(closed(r[3]) for r in kept[:70]):
        head += ". The papers behind these addresses are closed to programs, so do not open them: here you get their titles. For what stands in them search the headline, or go to the company's own site"
    lines = [f"- {t} | {who} | {' '.join(title.split())[:420 if at == 'TW' or ' [in the paper: ' in title else 170]} | {url}" for t, who, title, url in kept[:70]]
    return "\n".join([head, *lines, *([f"({len(kept) - 70} more: ask with words)"] if len(kept) > 70 else [])])


# ---------- every notice comes in by itself ----------
# Until 28 December 2026 a notice was seen only if a scout happened to ask for that country on that day, and the Korean list holds the last fifty only.
ZONES = {"JP": "Asia/Tokyo", "KR": "UTC", "TW": "Asia/Taipei", "HK": "Asia/Hong_Kong", "AU": "Australia/Sydney", "NO": "UTC", "NORDIC": "Europe/Stockholm", "GB": "Europe/London", "BR": "America/Sao_Paulo", "FR": "UTC"}
HOME = {"KR": "Asia/Seoul", "NO": "Europe/Oslo", "FR": "Europe/Paris"}      # these lists are written in UTC, but a day is a day of their own exchange
_FORMATS = ("%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M", "%d %b %Y %H:%M", "%d %b %Y %I:%M %p", "%d/%m/%Y %H:%M", "%d/%m/%Y %I:%M %p", "%Y-%m-%d")
OPENED, PATIENCE = 30, 240                       # papers opened per board and turn, and seconds given to them; what is left over is still on the list a quarter of an hour later
A_DAY, LESS = 200, {"HK": 80}                    # papers opened per board and day, one a second at most; what is over comes in with its headline alone, at once. Hong Kong: no more than before the longer list of words


def when(board: str, text: str) -> dt.datetime | None:
    """When it came out, in UTC. Each list writes it in its own way; a day without an hour counts as noon there."""
    text = " ".join(text.split())
    if re.fullmatch(r"1\d\d[01]\d[0-3]\d", text):   # Taiwan counts the years from 1911
        text = f"{int(text[:3]) + 1911}-{text[3:5]}-{text[5:]}"
    for f in _FORMATS:
        try:
            at = dt.datetime.strptime(text, f)
        except ValueError:
            continue
        at = at.replace(hour=12) if f == "%Y-%m-%d" else at
        return at.replace(tzinfo=ZoneInfo(ZONES[board])).astimezone(dt.UTC).replace(tzinfo=None)
    return None


def _board(board: str) -> int:
    from .collectors import store
    from .db import Item, kv_get, kv_set, select, session
    from .sources import closed
    source, out, opened, began = f"notices/{board}", [], 0, time.time()
    new = {_id(r): r for r in rows(board, 1 if board == "HK" else 2, 600) if not _dull(r[2])}      # younger than the pause between two turns, or every third turn sees the list of the last one
    with session() as db:
        waiting = json.loads(kv_get(db, f"notices_waiting_{board}", "{}"))      # not opened yet: tries and row. On file, because the server restarts and Korea's list holds the last fifty only
        new = {k: tuple(r) for k, (_, r) in waiting.items()} | new
        day, had = json.loads(kv_get(db, f"notices_opened_{board}", '["", 0]'))
        had = had if day == f"{_day()}" else 0
        for i in range(0, len(keys := list(new)), 400):
            for old in db.scalars(select(Item.external_id).where(Item.source == source, Item.external_id.in_(keys[i:i + 400]))):
                new.pop(old, None)
    left, room = {}, LESS.get(board, A_DAY) - had
    for key, (at, who, title, url) in new.items():
        text = ""
        if board != "TW" and opened < room and not closed(url) and (LOUD.search(title) or title.startswith("price sensitive")):        # Taiwan's list has the text in it
            tries = waiting.get(key, [0])[0]
            if opened >= OPENED or time.time() - began > PATIENCE:
                left[key] = [tries, (at, who, title, url)]
                continue
            opened += 1
            try:
                text = papers.text(url)[:6000]
            except Exception as e:
                log.info("notice %s could not be opened: %s", url, e)
                if tries < 2:                     # once it is stored nobody opens it again: two more turns first
                    left[key] = [tries + 1, (at, who, title, url)]
                    continue
            time.sleep(1)
        if board == "TW":
            title, text = brief(title), title.partition(" | ")[2]
        out.append(dict(source=source, source_tier=1, external_id=key, url=url, title=f"{who}: {' '.join(title.split())}"[:500], text=text, published_at=when(board, at), meta={"company": who, "exchange": board}))
    made = store(out)
    with session() as db:
        kv_set(db, f"notices_waiting_{board}", json.dumps(left))
        if opened:
            kv_set(db, f"notices_opened_{board}", json.dumps([f"{_day()}", had + opened]))
    return made


def collect() -> dict[str, int]:
    """All boards side by side, each asked by one hand only. A board that does not answer costs only itself."""
    def one(board: str) -> int:
        try:
            return _board(board)
        except Exception as e:
            log.warning("notices of %s failed: %s", board, type(e).__name__)
            return -1
    boards = [b for b in BOARDS if not barred(b)]
    with ThreadPoolExecutor(len(boards) or 1) as pool:
        return dict(zip(boards, pool.map(one, boards)))


TOOL: dict[str, Any] = {
    "name": "company_notices",
    "description": "What listed companies told their own stock exchange in the last days, first hand and mostly in the local language: plant stopped, contract cancelled, subsidiary insolvent, break-in, court ruling, big order. "
                   "Hardly any of it is ever written about in English, and what it means for a customer, supplier or rival in ANOTHER country is written down nowhere. "
                   f"country: {', '.join(BOARDS)} (NORDIC = Sweden, Denmark, Finland, Iceland; HK has most Chinese companies; an exchange that shuts programs out, as those of AU, NO and GB did in December 2026, is answered from the desk's own file alone: go to news_search for it). words (optional): only notices with one of these words, in the language of the list, separated by commas; they are looked for in the papers themselves too. days: up to 30, from the desk's own file. Open the address with fetch_url, unless the answer says that the papers are closed.",
    "input_schema": {"type": "object", "properties": {"country": {"type": "string"}, "words": {"type": "string"}, "days": {"type": "integer"}}, "required": ["country"]},
}

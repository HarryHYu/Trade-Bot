"""What a notice says beyond its bare title: which titles name a deed, what the lists themselves already tell, and how it is printed in the newspaper. The titles are real ones of 28 December 2026."""
import datetime as dt
import types

import httpx
import pytest

from tradebot import db, newspaper, notices, papers, pulse, sources

DEEDS = """Safran to acquire Triumph Geared Solutions
Eltel awarded EUR 47 million contract for power infrastructure at atNorth's new data center in Finland
Mycronic receives order for seven SLX mask writers
Moorebank thermal event and precautionary truck stand-down
BioInvent raises approximately SEK 428 million through an oversubscribed rights issue
NEW CUMULATED LITIGATION [Inside Information / Other - Litigation]
CFO/COO Resignation
MAJOR TRANSACTION DISPOSAL OF THE QINGXI PROPERTY [Major Transaction]
IRLAB appoints Jenny Sundqvist as new CEO
Skanska to carry out work at Sjölunda wastewater treatment plant in Malmö Sweden for about SEK 490M
DUROC FÖRVÄRVAR FINSK LEVERANTÖR AV INDUSTRIMASKINER OCH PRODUKTIONSLÖSNINGAR
Munters tecknar avtal om att avyttra affärsområdet FoodTech (Speria)
REBL GROUP OYJ ON MYYNYT KOKO OMISTUKSENSA ILKKA OYJ:SSÄ
Investors House täsmentää arviotaan H2 2026, Q4 2026 ja koko vuoden 2026 tuloksesta
Keyrus cède sa participation dans sa filiale Eridanis France
Eurobio Scientific: mise en oeuvre du retrait obligatoire
Fato Relevante: Conclusão do alongamento de dívidas financeiras
通期業績予想の修正に関するお知らせ
主要株主の異動に関するお知らせ
第三者割当による新株式及び第８回新株予約権の発行に係る払込完了に関するお知らせ
財務報告に係る内部統制の開示すべき重要な不備に関するお知らせ
부도발생(종속회사의주요경영사항)
주요사항보고서(전환사채권발행결정)
주권매매거래정지해제 (상장폐지에 따른 정리매매 개시)
本公司資通安全事故之說明
公告本公司參與認購燁聯鋼鐵(股)公司私募普通股
補充公告本公司總經理收到臺灣臺北地方法院刑事判決結果""".split("\n")
OTHERS = """Change in substantial holding
Weekly NTA Update
Notification Letter and Request Form to Registered Shareholders Circulars - [Other]
2027年2月期 第3四半期決算短信〔日本基準〕（連結）
Finansiell kalender
AAK invites to presentation of its fourth quarter and year-end report 2026
RAPPORT FINANCIER SEMESTRIEL 2026
감사보고서 (2025.12)""".split("\n")
ROUTINE = ["本公司受邀參加凱基證券舉辦之法人說明會。", "本公司受邀參加德信證券法⼈說明會", "本公司將召開線上法說會說明115年第4季營運成果", "inside information: Prepayments, Realkredit Danmark A/S",
           "Ekstraordinære indfrielser (CK 93)", "Acquisitions of own ordinary shares of series A in Karnov Group", "Återköp av aktier av serie B i Essity under vecka 52, 2026", "DELAY IN DESPATCH OF CIRCULAR"]


@pytest.mark.parametrize("title", DEEDS)
def test_a_title_that_names_a_deed_is_marked(title):
    assert notices.LOUD.search(title) and not notices._dull(title)


def test_what_names_no_deed_is_not_marked_and_what_comes_every_week_is_left_out():
    assert [t for t in OTHERS if notices.LOUD.search(t) and not notices._dull(t)] == []
    assert [t for t in ROUTINE if not notices._dull(t)] == []
    assert not notices._dull("說明三地開發地產公司(1438)於12月24日法說會中與本公司合作 開發個案內容")          # said at such a meeting, but not an invitation to one
    assert not notices._dull("ESCO Marginalen AB (publ) erbjuder återköp av Supplementärkapitalinstrument med förfall 2028")


FORM = ("1.事實發生日:115/12/28\n2.公司名稱:三商家購股份有限公司\n3.與公司關係(請輸入本公司或子公司):本公司\n4.相互持股比例:不適用\n5.因應措施:已通知會員。\n6.發生緣由:部分系統遭外部未授權存\n取會員資料。\n"
        "7.預計可能損失或影響:約新台幣3.5億元\n8.其他應敘明事項:無")


def test_taiwans_form_is_told_without_its_empty_boxes_and_why_comes_first():
    assert notices.brief(f"說明資訊安\n全事件 | {FORM}") == "說明資訊安全事件 | 發生緣由: 部分系統遭外部未授權存取會員資料。; 預計可能損失或影響: 約新台幣3.5億元; 因應措施: 已通知會員。"
    assert notices.brief("停工 | 說明") == "停工 | 說明" and notices.brief("停工 | 1.事實") == "停工 | 1.事實" and notices.brief("Trading halt") == "Trading halt"
    assert notices.brief("停工 | 1.事實發生日:115/12/28 2.其他:無").startswith("停工 | 1.事實發生日")             # a form of which nothing is left is shown as it came


def _serve(monkeypatch, body):
    monkeypatch.setattr(notices, "_kept", {})
    monkeypatch.setattr(pulse, "_get", lambda url, **k: httpx.Response(200, json=body, request=httpx.Request("GET", url)))


def test_the_nordic_list_says_which_ones_move_the_price_and_the_french_one_gives_the_symbol(monkeypatch):
    row = dict(published="2026-12-28 08:00:00", company="Munters Group AB", market="Main Market, Stockholm", messageUrl="https://n.example/1", cnsCategory="Inside information")
    _serve(monkeypatch, {"results": {"item": [row | {"headline": "Munters expands"}, row | {"headline": "INSIDE INFORMATION: Savox expands"}, row | {"headline": "Groen launches FORG'D", "cnsCategory": "Investor News"}]}})
    assert [r[2] for r in notices._nordic(1)] == ["inside information: Munters expands", "INSIDE INFORMATION: Savox expands", "Groen launches FORG'D"]
    assert notices.LOUD.search("inside information: Munters expands")
    row = dict(uin_dat_amf="2026-12-23T17:00:00+00:00", identificationsociete_iso_nom_soc="NEXITY", identificationsociete_iso_cd_isi="FR0010112524", informationdeposee_inf_tit_inf="Cession de Studéa")
    _serve(monkeypatch, {"results": [row | {"identificationsociete_iso_code_tkr_iso_cd_tkr": t} for t in ("NXI", "99999999", None)]})
    assert [r[1] for r in notices._france(1)] == ["NEXITY NXI.PA (FR0010112524)", "NEXITY (FR0010112524)", "NEXITY (FR0010112524)"]


def test_what_was_added_to_the_lists_brings_no_notice_in_a_second_time():
    import hashlib
    old = lambda *r: hashlib.sha1("|".join(r).encode()).hexdigest()[:24]                  # as it was reckoned until 29 December 2026
    assert notices._id(("", "三商 2945.TW", f"事件 | {FORM * 4}", "https://t")) == old("三商 2945.TW", f"事件 | {(FORM * 4)[:350]}", "https://t")
    assert notices._id(("", "NEXITY NXI.PA (FR0010112524)", "Cession", "https://f")) == old("NEXITY (FR0010112524)", "Cession", "https://f")
    assert notices._id(("", "Munters [Stockholm]", "inside information: Munters wins", "https://n")) == old("Munters [Stockholm]", "Munters wins", "https://n")


@pytest.fixture
def desk(monkeypatch, tmp_path):
    db.init_db(f"sqlite:///{tmp_path}/t.db")
    lists, opened = {}, []
    monkeypatch.setattr(notices, "_kept", {})
    monkeypatch.setattr(notices, "BOARDS", {b: (lambda days, b=b: lists[b]) for b in ("TW", "NORDIC")})
    monkeypatch.setattr(notices, "time", types.SimpleNamespace(time=lambda: 0, sleep=lambda s: None))
    monkeypatch.setattr(papers, "text", lambda url: opened.append(url) or "Kran AB has received an order for seven cranes. " * 20)
    lists.update(TW=[("1151228", "三商家購 2945.TW", f"說明資訊安全事件 | {FORM}", "https://t/all")], NORDIC=[("2026-12-28 08:00", "Kran AB [Stockholm]", f"Kran wins order for {n} cranes", f"https://n/{n}") for n in range(5)])
    return lists, opened


def _items():
    with db.session() as s:
        return s.scalars(db.select(db.Item).order_by(db.Item.id)).all()


def test_the_whole_paper_of_taiwan_is_kept_and_its_line_says_what_happened(desk, monkeypatch):
    notices.collect()
    got = next(i for i in _items() if i.source == "notices/TW")
    assert got.title.startswith("三商家購 2945.TW: 說明資訊安全事件 | 發生緣由: 部分系統") and "8.其他應敘明事項" in got.text
    day = dt.datetime(2026, 12, 28, 23)
    with db.session() as s:
        for i in s.scalars(db.select(db.Item)):
            i.observed_at = day
    line = next(x for x in newspaper.paper(day - dt.timedelta(hours=24))[0].split("\n") if "2945" in x)
    assert line.split("|", 1)[1].startswith("三商家購 2945.TW: 說明資訊安全事件 :: 發生緣由: 部分系統遭外部未授權存取會員資料。; 預計可能損失") and "事實發生日" not in line
    said = notices.company_notices("TW")
    assert "發生緣由: 部分系統遭外部未授權存取會員資料。" in said and "不適用" not in said
    assert "1 with 相互持股比例" in notices.company_notices("TW", "相互持股比例")                             # what the line leaves out can still be looked for


def test_a_board_opens_no_more_papers_a_day_than_it_may_and_the_rest_comes_with_its_headline(desk, monkeypatch):
    lists, opened = desk
    monkeypatch.setattr(notices, "A_DAY", 3)
    assert notices.collect()["NORDIC"] == 5 and len(opened) == 3 and sum(bool(i.text) for i in _items() if i.source == "notices/NORDIC") == 3
    day = notices._day()
    monkeypatch.setattr(notices, "_day", lambda back=0: day + dt.timedelta(days=1 - back))
    notices._kept.clear()
    lists["NORDIC"] = [("2026-12-29 08:00", "Kran AB [Stockholm]", f"Kran wins order for {n} lifts", f"https://m/{n}") for n in range(2)]
    assert notices.collect()["NORDIC"] == 2 and len(set(opened)) == 5


def test_hong_kong_is_not_asked_for_more_papers_than_before_the_longer_list():
    assert notices.LESS["HK"] <= 80 < notices.A_DAY


def test_a_notice_is_printed_from_its_deed_on_and_without_the_frame_of_its_table():
    assert newspaper._notice("[PDF, 2 pages] 8.10 am CET. Kran AB (“Kran”) with its seat in Lund, Sweden, has received an order for seven cranes worth SEK 44 million").endswith("has received an order for seven cranes worth SEK 44 million")
    assert newspaper._notice("| 1.대상종목 | (주)스코넥 | 보통주 | | 2.해제사유 | 상장폐지에 따른 정리매매 | |---|---| 3.해제일시 | 2026-12-30 |") == "1.대상종목 (주)스코넥 보통주 2.해제사유 상장폐지에 따른 정리매매 3.해제일시 2026-12-30"
    assert len(newspaper._notice("The company has sold its last mine. " * 20)) == 170


def test_the_notices_the_program_opens_by_itself_are_asked_for_under_its_own_name(monkeypatch):
    asked = []
    monkeypatch.setattr(sources, "safe_get", lambda url, headers, **k: asked.append(headers["User-Agent"]) or httpx.Response(200, text="<p>x</p>", request=httpx.Request("GET", url)))
    papers._get("https://view.news.eu.nasdaq.com/view?id=1")
    assert asked == ["researchbot research"]

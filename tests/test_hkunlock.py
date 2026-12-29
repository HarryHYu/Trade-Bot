import datetime as dt
import io
import json
import types
import zipfile
from zoneinfo import ZoneInfo

import pytest

from tradebot import borrow, db, facts, hkunlock, ledger, market, papers, pulse, recorder, sheets, simbroker

HK = ZoneInfo("Asia/Hong_Kong")
FREE = ["20260101", "20260217", "20260218", "20260219", "20260403", "20260404", "20260406", "20260407", "20260501", "20260525", "20260619", "20260701", "20261001", "20261019", "20261225", "20261226",
        "20270101", "20270206", "20270208", "20270209", "20270326", "20270327", "20270329", "20270405", "20270501", "20270513", "20270609", "20270701", "20270916", "20271001"]
RETURN = "Monthly Return Name of Issuer: X Class of shares Ordinary shares Type of shares H Stock code (if listed) {num} Listed on the exchange Yes "
MAINLAND = "Class of shares Ordinary shares Type of shares A Listed on the Exchange (Note 1) No Stock code (if listed) 603986 Description A Shares listed on the Shanghai Stock Exchange"


def book(rows, ns="", inline=False):
    """A small Excel file: shared words, empty cells left out, as Excel does it."""
    words, xml = [], []
    for i, r in enumerate(rows, 1):
        cells = []
        for j, v in enumerate(r):
            if v is None:
                continue
            ref = f"{chr(65 + j)}{i}"
            if isinstance(v, (int, float)):
                cells.append(f'<{ns}c r="{ref}"><{ns}v>{v}</{ns}v></{ns}c>')
            elif inline:
                cells.append(f'<{ns}c r="{ref}" t="inlineStr"><{ns}is><{ns}t>{v}</{ns}t></{ns}is></{ns}c>')
            else:
                words.append(v)
                cells.append(f'<{ns}c r="{ref}" s="3" t="s"><{ns}v>{len(words) - 1}</{ns}v></{ns}c>')
        xml.append(f'<{ns}row r="{i}">{"".join(cells)}<{ns}c r="Z{i}" s="1"/></{ns}row>')
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("xl/worksheets/sheet1.xml", f"<{ns}worksheet><{ns}sheetData>{''.join(xml)}</{ns}sheetData></{ns}worksheet>")
        z.writestr("xl/sharedStrings.xml", f"<{ns}sst>{''.join(f'<{ns}si><{ns}t xml:space=\"preserve\">{w}</{ns}t></{ns}si>' for w in words)}</{ns}sst>")
    return buf.getvalue()


serial = lambda d: (d - dt.date(1899, 12, 30)).days
HEAD = [None, "Stock Code", "Company Name at time of listing", "Date of Prospectus (dd/mm/yy)", "Date of Listing (dd/mm/yy)", "Sponsor(s)", "x", "y", "Funds Raised (HK$)", "Price"]


def report(*rows):
    fill = [(f"{8000 + i:05d}", f"Filler {i} Co., Ltd. - H shares", dt.date(2026, 6, 1), 1e8) for i in range(12)]
    out = [["New Listing Report"], HEAD]
    for code, name, day, raised in list(rows) + fill:
        out += [[1, code, name, serial(day) - 9, serial(day), "s", "a", "v", raised, 10], [None, '"', '"', '"', '"', '"', '"', '"', 5e8, 10]]
    return book(out)


def bars(turn_hkd=1e8, price=20.0, n=60, last=dt.datetime(2026, 12, 29, 1, 30)):
    days = [d for i in range(120) if (d := last - dt.timedelta(days=i)).weekday() < 5][:n][::-1]
    return [dict(t=d, o=price, h=price, l=price, c=price, v=turn_hkd / price) for d in days]


@pytest.fixture
def desk(tmp_path, monkeypatch):
    db.init_db(f"sqlite:///{tmp_path}/h.db")
    w = types.SimpleNamespace(now=dt.datetime(2026, 12, 29, 20, 0, tzinfo=HK), bars={}, paper={}, asked=[], rejected=[], fail=set(), allowed={},
                              report=report(("06082", "Shanghai Biren Technology Co., Ltd.- H shares", dt.date(2026, 1, 2), 9.7e8), ("02788", "Island Holdings Limited", dt.date(2026, 1, 2), 9e8)))

    def get(url, **k):
        w.asked.append(url)
        for f in w.fail:
            if f in url:
                raise OSError("down")
        if "1823" in url:
            return types.SimpleNamespace(content=("\ufeff" + json.dumps({"vcalendar": [{"vevent": [{"dtstart": [d, {"value": "DATE"}]} for d in FREE]}]})).encode())
        if "NLR" in url:
            return types.SimpleNamespace(content=w.report)
        if "prefix.do" in url:
            num = url.split("name=")[1][:5]
            return types.SimpleNamespace(text='callback({"more":"1","stockInfo":[{"stockId":7,"code":"%s","name":"X"}]});' % num)
        if "titleSearch" in url:
            return types.SimpleNamespace(json=lambda: {"result": json.dumps([{"TITLE": "Announcement", "FILE_LINK": "/a.pdf"}, {"TITLE": "Monthly Return of Equity Issuer", "FILE_LINK": "/r.pdf"}])})
        raise AssertionError(url)
    monkeypatch.setattr(pulse, "_get", get)
    monkeypatch.setattr(papers, "text", lambda url: w.paper["text"] if url.endswith("/r.pdf") else "")
    w.paper["text"] = RETURN.format(num="06082")
    monkeypatch.setattr(hkunlock, "_now", lambda: w.now)
    monkeypatch.setattr(hkunlock, "_lists", {})
    monkeypatch.setattr(hkunlock, "_asked", {"at": 0.0})
    monkeypatch.setattr(hkunlock, "_cfg", lambda: dict(enabled=True, min_turnover_hkd=2e7, sessions=5, max_borrow_fee_pct=100, max_open=4, exits={"stop_pct": 25}))
    monkeypatch.setattr(market, "bars", lambda s, r="6mo", i="1d": w.bars.get(s) or bars())
    monkeypatch.setattr(simbroker, "market_open", lambda s=None, now=None: False)
    monkeypatch.setattr(recorder, "on_thesis", lambda i: None)
    monkeypatch.setattr(ledger, "reject", lambda *a, **k: w.rejected.append(a + (k.get("group"),)))
    monkeypatch.setattr(borrow, "look", lambda s: None)
    monkeypatch.setattr(borrow, "allowed_hk", lambda s: w.allowed.get(s, True))
    return w


def theses():
    with db.session() as s:
        return [(t.ticker, t.direction, t.meta["source"], t.meta["enter"], t.meta["time_stop_days"]) for t in s.scalars(db.select(db.Thesis))]


def test_an_excel_file_is_read_cell_by_cell():
    rows = [["A &amp; B", None, 3], [None, "x"]]
    for ns in ("", "x:"):
        for inline in (False, True):
            got = sheets.rows(book(rows, ns, inline))
            assert got[0][:3] == ["A & B", "", "3"] and got[1][:2] == ["", "x"] and len(got[0]) == 26


def test_the_days_on_which_hong_kong_trades(desk):
    assert hkunlock.session_from(dt.date(2027, 1, 2)) == dt.date(2027, 1, 4)                         # a Saturday, after New Year
    assert hkunlock.session_from(dt.date(2027, 1, 4), -2) == dt.date(2026, 12, 30) and hkunlock.session_from(dt.date(2026, 12, 30), 5) == dt.date(2027, 1, 7)
    assert hkunlock.session_from(dt.date(2027, 2, 5), 1) == dt.date(2027, 2, 10)                     # Lunar New Year
    assert hkunlock.year_later(dt.date(2028, 2, 29)) == dt.date(2029, 2, 28)
    assert sum("1823" in u for u in desk.asked) == 1                                                 # asked once, then kept


def test_without_the_calendar_of_the_year_nothing_is_traded(desk):
    desk.fail.add("1823")
    with pytest.raises(ValueError):
        hkunlock.run()
    assert theses() == []


def test_only_the_share_that_comes_free_two_sessions_later_is_shorted_once(desk):
    assert len(hkunlock.run()) == 1
    assert theses() == [("6082.HK", "short", "hk_unlock", "next_open", 6)]       # 30, 31 December, 4, 5, 6 January; out at the opening of the 7th, New Year counted as a weekday
    assert hkunlock.run() == []
    with db.session() as s:
        t = s.scalars(db.select(db.Thesis)).one()
        assert "listed on 02 January 2026" in t.driver and "04 January 2027" in t.driver and t.meta["exits"] == {"stop_pct": 25}


@pytest.mark.parametrize("now, n", [(dt.datetime(2026, 12, 28, 20, 0), 0), (dt.datetime(2026, 12, 29, 10, 0), 0), (dt.datetime(2026, 12, 29, 16, 20), 0), (dt.datetime(2026, 12, 29, 16, 40), 1),
                                    (dt.datetime(2026, 12, 30, 9, 0), 1), (dt.datetime(2026, 12, 30, 9, 26), 0), (dt.datetime(2026, 12, 30, 20, 0), 1), (dt.datetime(2026, 12, 31, 20, 0), 0),
                                    (dt.datetime(2027, 1, 3, 20, 0), 0)])
def test_only_on_the_evening_and_the_morning_before(desk, now, n):
    """Two sessions before the shares come free, or, when that was missed, one."""
    desk.now = now.replace(tzinfo=HK)
    assert len(hkunlock.run()) == n


def test_a_company_with_mainland_shares_is_only_written_down(desk):
    desk.paper["text"] = RETURN.format(num="06082") + MAINLAND
    assert hkunlock.run() == [] and len(desk.rejected) == 1 and desk.rejected[0][:3] == ("6082.HK", "short", "hk_unlock") and "mainland" in desk.rejected[0][3]
    assert hkunlock.flag("6082.HK") is None and hkunlock.run() == [] and len(desk.rejected) == 1


@pytest.mark.parametrize("text, known", [("some other paper about 06082", False), ("Stock code (if listed) 03317 H", False), ("", False)])
def test_when_the_monthly_return_cannot_be_read_it_waits(desk, text, known):
    desk.paper["text"] = text
    assert hkunlock.run() == [] and desk.rejected == []
    desk.paper["text"] = RETURN.format(num="06082")
    assert len(hkunlock.run()) == 1


def test_what_the_monthly_return_says():
    m = lambda t: hkunlock.mainland_class(RETURN.format(num="03317") + t, "03317")
    assert m(MAINLAND) and m("Type of shares Class A Listed on the exchange No") and m("Type of shares A Stock code (if listed) 000333") and m("Type of shares Other Stock code (if listed) 920116")
    assert not m("") and not m("Class of shares Unlisted shares Type of shares Other type Domestic shares") and not m("PROPOSED A SHARE LISTING PLAN ON THE SHENZHEN STOCK EXCHANGE")
    assert not m("Shenzhen Xunce Technology Co., Ltd. Description H shares listed on the Main Board of the Hong Kong Stock Exchange")


def test_a_little_traded_share_is_left_out_without_a_word(desk):
    desk.bars["6082.HK"] = bars(1.9e7)
    assert hkunlock.run() == [] and desk.rejected == [] and not any("titleSearch" in u for u in desk.asked)


def test_borrowing_decides(desk, monkeypatch):
    desk.allowed["6082.HK"] = None                                                                  # neither list can be read: again later
    assert hkunlock.run() == [] and desk.rejected == []
    monkeypatch.setattr(borrow, "look", lambda s: (0.0, 0))
    assert hkunlock.run() == [] and "shares to borrow" in desk.rejected[0][3]
    assert "first year in Hong Kong ends on 2027-01-04" in hkunlock.flag("6082.HK")                   # and nobody buys it meanwhile
    assert any("first year" in x for x in facts.no_buy("6082.HK")) and hkunlock.flag("AAPL") is None
    desk.now = dt.datetime(2027, 1, 8, 12, 0, tzinfo=HK)
    assert hkunlock.flag("6082.HK") is None


def test_a_share_we_are_short_already_is_not_taken_twice(desk):
    with db.session() as s:
        s.add(db.Thesis(ticker="6082.HK", security_type="x", direction="short", tier="small", probability=.5, expected_move_pct=5, horizon_days=5, checks=[], catalysts=[], driver="d", mechanism="m",
                        kill_criteria=[], summary="s", evidence=[], meta={"source": "claude_code", "enter": "x", "time_stop_days": 1}))
    assert hkunlock.run() == [] and desk.rejected == [] and len(theses()) == 1


def test_a_report_that_is_too_short_is_not_believed(desk):
    desk.now = dt.datetime(2027, 6, 1, 20, 0, tzinfo=HK)
    desk.report = book([["New Listing Report"], HEAD, [1, "06082", "X - H shares", 1, serial(dt.date(2026, 1, 2)), "s", "a", "v", 1, 1]])
    with pytest.raises(ValueError):
        hkunlock.listings(2026)


def test_a_company_that_only_moved_or_a_fund_is_no_offer(desk):
    desk.report = report(("01111", "Moved Co., Ltd. - H shares", dt.date(2026, 1, 2), "N/A"), ("01112", "China Fund - H shares", dt.date(2026, 1, 2), 1e8), ("01113", "Class B Co. - B - H shares", dt.date(2026, 1, 2), 1e8))
    assert [x["name"] for x in hkunlock.listings(2026) if x["code"].startswith("111")] == ["Class B Co. - B"]


# ---------- what the independent review of 28 December 2026 found ----------
def test_a_silent_calendar_is_asked_once_and_the_kept_one_goes_on(desk):
    hkunlock.holidays(2027)
    with db.session() as s:
        kept = json.loads(db.kv_get(s, hkunlock.FREE_DAYS))
        db.kv_set(s, hkunlock.FREE_DAYS, json.dumps(kept | {"at": "2026-11-01T00:00:00"}))
    desk.fail.add("1823")
    hkunlock._asked["at"], n = 0.0, len(desk.asked)
    assert len(hkunlock.run()) == 1 and sum("1823" in u for u in desk.asked[n:]) == 1


def trade(state, created=None, hold=None, tk="6082.HK", source="readers", **meta):
    with db.session() as s:
        t = db.Thesis(ticker=tk, direction="short", tier="small", probability=.6, expected_move_pct=9, horizon_days=9, driver="x", mechanism="x", summary="x", status="open", meta={"source": source} | meta, opened_at=created or db.utcnow())
        s.add(t)
        s.flush()
        if state:
            s.add(db.Proposal(thesis_id=t.id, symbol=tk, side="sell", qty=1, entry_ref_price=1, stop_price=2, take_profit=.5, notional=1, risk_usd=1, rationale="", client_order_id=f"c{t.id}", expires_at=db.utcnow(), state=state, hold_until=hold))
        return t.id


@pytest.mark.parametrize("state, days, n", [("closed", 60, 1), ("rejected", 1, 1), (None, 60, 1), ("filled", 60, 0), ("approved", 0, 0), (None, 0, 0)])
def test_only_a_short_that_is_still_there_keeps_the_rule_out(desk, state, days, n):
    trade(state, db.utcnow() - dt.timedelta(days=days))
    assert len(hkunlock.run()) == n and (n or "already short" in json.dumps(seen()))


def test_a_short_the_limits_refused_keeps_the_rule_out_no_longer(desk):
    trade(None, order_checked=True)
    assert len(hkunlock.run()) == 1


def seen():
    with db.session() as s:
        return json.loads(db.kv_get(s, hkunlock.KEY) or "{}")


def test_a_busy_database_does_not_lose_the_case(desk, monkeypatch):
    monkeypatch.setattr(hkunlock, "rules_todo", lambda *a: 1 / 0)
    with pytest.raises(ZeroDivisionError):
        hkunlock.run()
    assert seen() == {} and theses() == []
    monkeypatch.setattr(hkunlock, "rules_todo", db.rules_todo)
    assert len(hkunlock.run()) == 1 and list(seen()) == ["6082.HK"]


def test_one_bad_line_or_one_missing_report_costs_only_itself(desk, monkeypatch):
    rows = sheets.rows(desk.report)
    bad = [r[:] for r in rows]
    bad.insert(3, ["", "02790", "Odd Co., Ltd. - H shares", "", "soon (Note)", "", "", "", "5", ""] + [""] * 20)
    bad.insert(3, ["", "02791", "Island Ltd.", "", "soon", "", "", "", "5", ""] + [""] * 20)
    monkeypatch.setattr(sheets, "rows", lambda b: bad)
    got = [x["code"] for x in hkunlock.listings(2026)]
    assert "6082.HK" in got and "2790.HK" not in got and len(got) == 13
    monkeypatch.setattr(sheets, "rows", lambda b: rows)
    hkunlock._lists.clear()
    desk.fail.add("NLR2025")
    assert len(hkunlock.run()) == 1


def test_the_comparison_group_is_kept_apart(desk, monkeypatch):
    desk.paper["text"] = RETURN.format(num="06082") + MAINLAND
    hkunlock.run()
    with db.session() as s:
        db.kv_set(s, hkunlock.KEY, "{}")
    desk.paper["text"] = RETURN.format(num="06082")
    monkeypatch.setattr(borrow, "look", lambda s: (0.0, 0))
    hkunlock.run()
    assert [r[-1] for r in desk.rejected] == ["nothing comes free", "other reasons"]


def test_no_calendar_is_needed_for_a_day_a_year_away(desk):
    desk.report = report(("06082", "Shanghai Biren Technology Co., Ltd.- H shares", dt.date(2026, 1, 2), 9.7e8), ("02799", "Late Co., Ltd. - H shares", dt.date(2026, 12, 31), 9e8))
    hkunlock._lists.clear()
    real = hkunlock.year_later
    assert real(dt.date(2028, 12, 31)).year == 2029 and len(hkunlock.run()) == 1


def test_what_leaves_at_the_same_opening_takes_no_place(desk, monkeypatch):
    from tradebot import execution
    soon, later, overdue = db.utcnow() + dt.timedelta(hours=12), db.utcnow() + dt.timedelta(days=4), db.utcnow() - dt.timedelta(days=3)
    monkeypatch.setattr(execution, "_risk_reject", lambda th, why: desk.rejected.append(why))
    monkeypatch.setattr(execution, "auto_approve", lambda ids: None)
    monkeypatch.setattr(execution, "load_yaml", lambda f: {"hk_unlock": {"max_open": 2}} if f == "strategy.yaml" else {})
    monkeypatch.setattr(execution, "check_portfolio", lambda *a: [])
    monkeypatch.setattr(execution, "_card_limit", lambda *a: [])
    monkeypatch.setattr(execution, "is_halted", lambda s: False)
    monkeypatch.setattr(execution, "size", lambda *a: types.SimpleNamespace(qty=10, notional=100, risk_usd=10, stop=25, take_profit=5, reasons=[]))
    monkeypatch.setattr(execution, "get_broker", lambda: types.SimpleNamespace(account=lambda: {"equity": 1e4, "last_equity": 1e4}, last_price=lambda s: 20.0, daily_bars=lambda s: bars(), positions=lambda: []))
    for i, hold in enumerate((soon, soon, later)):
        trade("filled", hold=hold, tk=f"200{i}.HK", source="hk_unlock")
    new = trade(None, tk="6082.HK", source="hk_unlock")
    assert execution._propose(new)
    trade("filled", hold=overdue, tk="2009.HK", source="hk_unlock")             # a halted share that could not be left
    assert not execution._propose(trade(None, tk="6083.HK", source="hk_unlock")) and "already" in desk.rejected[-1]


def test_what_nobody_lends_at_noon_is_asked_for_again_until_the_opening_and_the_day_after(desk, monkeypatch):
    lent = {"6082.HK": (12.0, 0)}
    monkeypatch.setattr(borrow, "look", lent.get)
    assert hkunlock.run() == hkunlock.run() == [] and len(desk.rejected) == 1 and sum("titleSearch" in u for u in desk.asked) == 1      # written down once, its paper opened once
    lent["6082.HK"] = (12.0, 50_000)
    assert len(hkunlock.run()) == 1 and hkunlock.run() == []


def test_a_share_that_can_be_borrowed_a_day_later_is_shorted_a_day_later(desk, monkeypatch):
    lent = {"6082.HK": (250.0, 10**6)}
    monkeypatch.setattr(borrow, "look", lent.get)
    assert hkunlock.run() == []
    with db.session() as s:                                         # as the version before wrote it down
        rows = hkunlock._seen(s)
        rows["6082.HK"].pop("again")
        db.kv_set(s, hkunlock.KEY, json.dumps(rows))
    desk.now, lent["6082.HK"] = dt.datetime(2026, 12, 30, 20, 0, tzinfo=HK), (30.0, 10**6)
    assert len(hkunlock.run()) == 1
    with db.session() as s:
        row = hkunlock._seen(s)["6082.HK"]
    assert (row["from"], row["entry"], row["again"]) == ("2026-12-29", "2026-12-31", False)


@pytest.mark.parametrize("status, n", [("open", 1), ("killed", 0)])
def test_a_short_called_off_at_the_opening_is_tried_once_more_a_day_later(desk, status, n):
    """Nobody lent the shares at that minute, or no place was free. What somebody dropped on purpose stays dropped."""
    first, = hkunlock.run()
    with db.session() as s:
        s.add(db.Proposal(thesis_id=first, symbol="6082.HK", side="sell", qty=1, entry_ref_price=1, notional=1, rationale="", client_order_id="off", state="canceled", note="cannot be borrowed: 0 shares available"))
        s.get(db.Thesis, first).status = status
    assert hkunlock.run() == []                                     # for the same opening nothing new
    desk.now = dt.datetime(2026, 12, 30, 20, 0, tzinfo=HK)
    assert len(again := hkunlock.run()) == n
    if again:
        with db.session() as s:
            s.get(db.Thesis, again[0]).meta = s.get(db.Thesis, again[0]).meta | {"order_checked": True}        # the limits refused it: no third idea every ten minutes
        assert hkunlock.run() == []
    desk.now = dt.datetime(2026, 12, 31, 20, 0, tzinfo=HK)
    assert hkunlock.run() == []

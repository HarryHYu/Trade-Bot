"""What a second pair of eyes found in the quick release of 29 December 2026: each of these failed on the code as it was."""
import datetime as dt
import json
import types
from zoneinfo import ZoneInfo

import httpx
import pytest

from tradebot import collectors, db, filings, health, llm, market, notices, pulse, simbroker, sources, telegram


@pytest.fixture(autouse=True)
def fresh(tmp_path, monkeypatch):
    db.init_db(f"sqlite:///{tmp_path}/s.db")
    for name in ("_kept", "_gb_past"):
        monkeypatch.setattr(notices, name, {})
    monkeypatch.setattr(health, "_told", {})
    monkeypatch.setattr(health, "stops", {})             # other tests run the trading pass
    monkeypatch.setattr(llm, "failing", {})


# ---------- the lists ----------
def _tdnet(name, title):
    return {"pubdate": "2026-12-29 09:00:00", "company_name": name, "company_code": "12340", "title": title, "document_url": "https://x.example/r?https://x.example/1.pdf"}


def test_one_odd_line_does_not_cost_the_whole_of_japan(monkeypatch):
    """Seen live on 29 December 2026 at 04:31 UTC: KeyError 'Tdnet' in the second of the two lists, and nothing of the first was kept."""
    days = [[{"Tdnet": _tdnet("A", "one")}], [{"Tdnet": _tdnet("B", "two")}, {"TDnet": _tdnet("C", "three")}, {"note": "maintenance"}]]
    monkeypatch.setattr(pulse, "_get", lambda url, **k: httpx.Response(200, json={"items": days.pop(0)}))
    assert [r[2] for r in notices._japan(2)] == ["one", "two", "three"]


def test_a_list_of_japan_in_another_form_is_a_failure_and_not_an_empty_day(monkeypatch):
    monkeypatch.setattr(pulse, "_get", lambda url, **k: httpx.Response(200, json={"items": [{"note": "moved"}]}))
    with pytest.raises(LookupError):
        notices._japan(1)


LINE = '<tr><td>29 Dec 2026 07:00 AM</td><td>RNS</td><td>Firm (AB)</td><td><a class="announcement-link" href="https://x.example/{0}">Contract {0}</a></td></tr>'


def test_a_refused_third_page_of_london_does_not_cost_the_first_two(monkeypatch):
    def get(url, **k):
        n = int(url.split("page=")[1]) if "page=" in url else 1
        if n == 3:
            raise httpx.HTTPStatusError("429", request=httpx.Request("GET", url), response=httpx.Response(429))
        return httpx.Response(200, text="".join(LINE.format(f"{n}-{i}") for i in range(50)))
    monkeypatch.setattr(pulse, "_get", get)
    assert len(notices._britain(1)) == 100
    notices._britain(2)
    assert not notices._gb_past                      # half a day is not kept as a whole one


def test_an_empty_page_is_not_kept_as_yesterday_for_ever(monkeypatch):
    monkeypatch.setattr(notices, "_day", lambda back=0: dt.date(2026, 12, 30) - dt.timedelta(days=back))
    pages = ["<html>we are back soon</html>", LINE.format(1)]
    monkeypatch.setattr(pulse, "_get", lambda url, **k: httpx.Response(200, text=pages.pop(0) if "2026-12-29" in url else ""))
    assert notices._britain(2) == [] and len(notices._britain(2)) == 1


def test_every_turn_asks_the_exchange_anew(monkeypatch):
    """Turns come 900 seconds apart, give or take milliseconds, and the list was kept for 900: every third turn read the old one. Korea's holds fifty lines, two hours' worth at noon of a quiet day."""
    asked, now = [], [1000.0]
    monkeypatch.setattr(notices, "time", types.SimpleNamespace(time=lambda: now[0], sleep=lambda s: None))
    monkeypatch.setitem(notices.BOARDS, "KR", lambda days: asked.append(now[0]) or [])
    notices._board("KR")
    now[0] += 899.996
    notices._board("KR")
    assert len(asked) == 2


# ---------- searches ----------
def _feed(entries):
    return httpx.Response(200, content=('<rss version="2.0"><channel><title>x</title>' + "".join(
        f"<item><title>t{i}</title><guid>{i}</guid><link>https://x.example/{i}</link><pubDate>{at:%a, %d %b %Y %H:%M:%S} GMT</pubDate></item>" for i, at in entries) + "</channel></rss>").encode())


def _untriaged():
    with db.session() as s:
        return len(s.scalars(db.select(db.Item.id).where(db.Item.triaged.is_(False))).all())


def test_the_first_answer_to_new_words_does_not_flood_the_queue(monkeypatch):
    """34 searches with sixty entries of three days each: 2,040 for a model that reads 68 an hour."""
    hours = lambda n: db.utcnow() - dt.timedelta(hours=n)
    monkeypatch.setattr(sources, "safe_get", lambda url, *a, **k: _feed([(f"{url[-2:]}-{i}", hours(i * 1.2 + .5)) for i in range(60)]))
    feeds = [{"name": f"news/{i}", "url": f"https://one.example/?q={i:02}"} for i in range(34)]
    assert collectors.rss(feeds) == 2040
    assert _untriaged() == 34 * 10                                          # those of the last twelve hours
    monkeypatch.setattr(sources, "safe_get", lambda url, *a, **k: _feed([(f"later-{url[-2:]}", hours(20))]))
    collectors.rss(feeds)
    assert _untriaged() == 34 * 11                                          # from then on whatever is new is read


def test_three_dead_searches_do_not_silence_the_others(monkeypatch):
    asked = []

    def get(url, *a, **k):
        asked.append(url)
        return httpx.Response(400, content=b"bad query") if url.endswith(("/1", "/4", "/7")) else _feed([(url, db.utcnow())])
    monkeypatch.setattr(sources, "safe_get", get)
    collectors.rss([{"name": f"news/{i}", "url": f"https://one.example/{i}"} for i in range(20)])
    assert len(asked) == 20


# ---------- the alarm for silence ----------
OPEN = {"JP": "Asia/Tokyo .T", "KR": "Asia/Seoul .KS", "TW": "Asia/Taipei .TW", "HK": "Asia/Hong_Kong .HK", "AU": "Australia/Sydney .AX", "NO": "Europe/Oslo .OL", "NORDIC": "Europe/Stockholm .HE", "GB": "Europe/London .L",
        "FR": "Europe/Paris .PA", "BR": "America/Sao_Paulo .SA"}


def _world(first: dt.date, days: int) -> dict[str, list[dt.datetime]]:
    """When each list brings something, if every exchange files from 9 to 17 on each of its own working days, and the SEC until ten at night."""
    out: dict[str, list[dt.datetime]] = {}
    for d in (first + dt.timedelta(days=n) for n in range(days)):
        for b, x in OPEN.items():
            zone, suffix = x.split()
            if d.weekday() < 5 and d not in simbroker.closed_days("X" + suffix):
                at = [dt.datetime.combine(d, dt.time(h), ZoneInfo(zone)).astimezone(dt.UTC).replace(tzinfo=None) for h in range(9, 18)]
                out.setdefault(f"notices/{b}", []).extend([at[0] + dt.timedelta(days=1)] if b == "BR" else at)       # Brazil's file comes a night later
        if d.weekday() < 5 and d not in market._holidays(d.year):
            out.setdefault("sec/8-K", []).extend(dt.datetime.combine(d, dt.time(h), ZoneInfo("America/New_York")).astimezone(dt.UTC).replace(tzinfo=None) for h in range(6, 22))
    return out


def test_new_year_is_no_alarm(monkeypatch):
    import bisect
    world, sent, now = _world(dt.date(2026, 12, 14), 26), [], [dt.datetime(2026, 12, 29, 6)]
    monkeypatch.setattr(health, "utcnow", lambda: now[0])
    monkeypatch.setattr(health, "last_seen", lambda: {"news/a": now[0]} | {s: at[bisect.bisect(at, now[0]) - 1] for s, at in world.items()})
    monkeypatch.setattr(health, "_behind", lambda: [])
    monkeypatch.setattr(health, "disk_free_gb", lambda: 50.0)
    monkeypatch.setattr(telegram, "send", lambda text, **k: sent.append(f"{now[0]:%a %d %b %H:%M}: {' '.join(text.split()[2:5])}") or True)
    while now[0] < dt.datetime(2027, 1, 7):
        health.check()
        now[0] += dt.timedelta(minutes=30)
    assert sent == []


def test_a_list_that_is_really_dead_is_still_told_and_once_a_week(monkeypatch):
    sent, now = [], [dt.datetime(2027, 1, 12, 6)]
    monkeypatch.setattr(health, "utcnow", lambda: now[0])
    monkeypatch.setattr(health, "last_seen", lambda: {"news/a": now[0], "notices/JP": dt.datetime(2027, 1, 12, 6)})
    monkeypatch.setattr(health, "_behind", lambda: [])
    monkeypatch.setattr(health, "disk_free_gb", lambda: 50.0)
    monkeypatch.setattr(telegram, "send", lambda text, **k: sent.append(now[0]) or True)
    while now[0] < dt.datetime(2027, 1, 25):
        health.check()
        now[0] += dt.timedelta(minutes=30)
    assert len(sent) == 2 and sent[0] < dt.datetime(2027, 1, 14, 12)


def test_the_last_time_of_every_source_is_found_without_reading_every_item():
    collectors.store([dict(source=s, source_tier=1, external_id=str(i), title="x", observed_at=dt.datetime(2026, 12, 1 + i)) for i, s in enumerate(("news/a", "news/a", "sec/4"))])
    assert health.last_seen() == {"news/a": dt.datetime(2026, 12, 2), "sec/4": dt.datetime(2026, 12, 3)}
    seen = []
    from sqlalchemy import event, text
    event.listen(db._engine, "before_cursor_execute", lambda c, cur, sql, p, *a: seen.append((sql, p)))
    health.last_seen()
    with db.session() as s:
        plan = " / ".join(r[3] for r in s.connection().exec_driver_sql("EXPLAIN QUERY PLAN " + seen[0][0], seen[0][1]).all())
    assert "SCAN items USING INDEX" not in plan and "COVERING INDEX" in plan


def test_the_status_file_says_what_is_wrong_while_telegram_is_away(monkeypatch):
    monkeypatch.setattr(health, "problems", lambda: {"disk": "full"})
    monkeypatch.setattr(telegram, "send", lambda *a, **k: (_ for _ in ()).throw(httpx.ConnectError("no")))
    try:
        health.check()
    except httpx.ConnectError:
        pass
    with db.session() as s:
        assert json.loads(db.kv_get(s, "health", "{}")) == {"disk": "full"} and json.loads(db.kv_get(s, "health_told", "{}")) == {}


def test_a_model_that_nobody_asks_any_more_is_no_alarm(monkeypatch):
    monkeypatch.setattr(health, "_behind", lambda: [])
    ago = lambda **k: db.utcnow() - dt.timedelta(**k)
    monkeypatch.setattr(llm, "failing", {"old-model": [ago(days=5), ago(days=4), "gone"], "judge": [ago(hours=9), ago(hours=1), "529"]})
    assert {k for k in health.problems() if k.startswith("api")} == {"api judge"}


# ---------- filings ----------
def test_a_start_while_the_sec_is_busy_does_not_use_up_the_deep_first_pass(monkeypatch):
    monkeypatch.setattr(filings, "_passes", [0])
    monkeypatch.setattr(filings, "load_yaml", lambda name: {"filings": {"forms": ["8-K"], "pages": 3}})
    monkeypatch.setattr(filings, "_get", lambda url: (_ for _ in ()).throw(httpx.ConnectTimeout("busy")))
    filings.collect()
    assert filings._passes == [0]


def test_japans_list_without_its_wrapping_is_read(monkeypatch):
    """Since 28 December 2026 every line comes bare: {"id": …, "pubdate": …} instead of {"Tdnet": {…}}."""
    line = {"id": "1303565", "pubdate": "2026-12-28 19:00:00", "company_code": "70630", "company_name": "Ｇ－Ｂｉｒｄｍａｎ", "title": "資金の借入に係る返済期日の延長に関するお知らせ",
            "document_url": "https://www.release.tdnet.info/inbs/140120261228504730.pdf", "url_xbrl": None, "update_history": None}

    class Answer:
        def json(self): return {"items": [line, {"Tdnet": line | {"company_code": "99840"}}]}
    monkeypatch.setattr(notices.pulse, "_get", lambda *a, **k: Answer())
    assert [r[1][-6:] for r in notices._japan(1)] == ["7063.T", "9984.T"]

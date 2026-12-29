"""The review of "ops" (29 December 2026): does the protection stop a healthy bot, and does a rebuilt account go on as the lost one would have?"""
import datetime as dt
import errno
import fcntl
import json
import sqlite3
import types
from pathlib import Path

import pytest
from sqlalchemy import event

from tradebot import borrow, config, db, execution, feed, hedge, main, market, scan, simbroker, telegram
from tradebot.db import Prediction, Proposal, Thesis, select, session

from test_pipeline import world  # noqa: F401


# ---------- the bot must start ----------

@pytest.fixture
def started(tmp_path, monkeypatch):
    """main.run in a folder of its own, without the scheduler. Where it would wait for ever, it raises."""
    monkeypatch.chdir(tmp_path)
    log = []

    class Sch:
        def __init__(self, **k): pass
        def add_job(self, *a, **k): pass
        def start(self): log.append("runs")

    def for_ever(s):
        raise TimeoutError("not started")
    monkeypatch.setattr(main, "BlockingScheduler", Sch)
    monkeypatch.setattr(main, "time", types.SimpleNamespace(sleep=for_ever))
    for where, name in ((telegram, "start_listener"), (telegram, "send_later"), (main.explore, "recover"), (main.brain, "recover"), (execution, "recover"), (main.ledger, "seed")):
        monkeypatch.setattr(where, name, lambda *a, **k: None)
    monkeypatch.setattr(telegram, "_api", lambda *a, **k: None)
    return log


def _url(monkeypatch, url):
    monkeypatch.setattr(main, "get_settings", lambda: config.Settings(database_url=url, _env_file=None))
    monkeypatch.setattr(db, "get_settings", main.get_settings)


@pytest.mark.parametrize("url", ["sqlite:///data/tradebot.db", "sqlite:///{here}/data/tradebot.db", "sqlite+pysqlite:///data/tradebot.db", "sqlite:///data/tradebot.db?timeout=30", "sqlite:///:memory:", "sqlite://"])
def test_the_bot_starts_twice_however_its_database_is_written(started, tmp_path, monkeypatch, url):
    """With "?timeout=30" behind the name, or in memory, the second start and every one after it said "the database is gone"."""
    _url(monkeypatch, url.format(here=tmp_path))
    main.run()
    main.run()
    assert started == ["runs", "runs"] and (tmp_path / "data/desk_exists").exists() == ("data/" in url)


def test_a_start_without_a_database_does_not_forbid_the_next_one(started, monkeypatch):
    """test_known_readers starts the bot with init_db switched off: it left data/desk_exists in the checkout, and the next run of the tests hung for ever."""
    _url(monkeypatch, "sqlite:///data/tradebot.db")
    monkeypatch.setattr(main, "init_db", lambda: None)
    main.run()
    main.run()
    assert started == ["runs", "runs"]


@pytest.mark.parametrize("trouble", ["no locks", "no lock file", "no mark"])
def test_a_folder_that_takes_no_lock_or_mark_does_not_stop_the_bot(started, tmp_path, monkeypatch, trouble):
    """A disk without room for one more file, a file of another user, a drive that knows no locks: the bot itself runs on all of them, and restarted for ever."""
    _url(monkeypatch, "sqlite:///data/tradebot.db")

    def no(*a, **k):
        raise OSError(errno.ENOLCK, "no locks available")
    if trouble == "no locks":
        monkeypatch.setattr(fcntl, "flock", no)
    elif trouble == "no lock file":
        (tmp_path / "data/bot.lock").mkdir(parents=True)
    else:
        monkeypatch.setattr(Path, "touch", no)
    main.run()
    assert started == ["runs"]


def test_the_nightly_copy_of_nothing_is_no_account(tmp_path):
    """The server is set up in the evening with a slip in .env, at 03:15 cron copies a database that does not exist yet: one page. Repaired in the morning, the bot said that its database was gone."""
    def nightly(name, day):
        a, b = sqlite3.connect(tmp_path / name), sqlite3.connect(tmp_path / f"backup-{day}.db")
        a.backup(b)
        a.close(), b.close()
    nightly("tradebot.db", "Tue")
    assert (tmp_path / "backup-Tue.db").stat().st_size and main.database_trouble(tmp_path / "tradebot.db") is None
    db.init_db(f"sqlite:///{tmp_path}/real.db")
    nightly("real.db", "Wed")
    assert "gone" in main.database_trouble(tmp_path / "tradebot.db")


def test_a_message_that_telegram_refused_is_sent_again(tmp_path, monkeypatch):
    """{"ok": false} is an answer too: it counted as told, and the owner never heard that the bot was not running."""
    answers, sent = [None, {"ok": False, "description": "Too Many Requests"}, {"ok": True}], []
    monkeypatch.setattr(telegram, "_api", lambda *a, **k: sent.append(k["text"]) or answers[len(sent) - 1])
    (tmp_path / "desk_exists").touch()

    def minute(s):
        minute.n += 1
        if minute.n == 5:
            (tmp_path / "desk_exists").unlink()
    minute.n = 0
    monkeypatch.setattr(main, "time", types.SimpleNamespace(sleep=minute))
    main.wait_for_database(tmp_path / "t.db")
    assert len(sent) == 3


# ---------- the account that is built again ----------

def _rows(path):
    con = sqlite3.connect(path)
    con.row_factory = sqlite3.Row
    out = {t: {tuple(r)[0]: dict(r) for r in con.execute(f"SELECT * FROM {t}")} for t in ("sim_positions", "sim_orders", "proposals", "theses", "predictions", "kv")}
    con.close()
    return out


def _bet(symbol, side, qty, stop=None, target=None, opened=None, state="filled", p=None, tier="small", kind="general", status="open", **meta):
    """A trade as the bot leaves it in the database."""
    direction, opened = "long" if side == "buy" else "short", opened or db.utcnow() - dt.timedelta(days=3, hours=1)
    with session() as s:
        t = Thesis(ticker=symbol, driver="d", mechanism="m", direction=direction, probability=.6, expected_move_pct=10, horizon_days=5, tier=tier, security_type=kind, status=status, opened_at=opened,
                   checks=[{"name": "real", "verdict": "pass"}], evidence=[{"note": "long"}], situation_snapshot="long", meta=meta)
        s.add(t)
        s.flush()
        tid = t.id
        if state:
            px = simbroker.quote(symbol)
            s.add(Proposal(thesis_id=tid, symbol=symbol, side=side, qty=qty, entry_ref_price=px, stop_price=stop, take_profit=target, notional=qty * px, risk_usd=50.0, client_order_id=f"tb-{symbol}-{tid}",
                           state=state, created_at=opened, decided_at=opened, decided_by="telegram:1234567890", rationale="long", **(p or {})))
    if state == "filled":
        simbroker.SimBroker().submit_bracket(symbol, side, qty, None, None, f"tb-{symbol}-{tid}")
        with session() as s:
            o = s.get(simbroker.SimOrder, f"tb-{symbol}-{tid}")
            o.created_at = o.filled_at = opened + dt.timedelta(minutes=5)
            r = s.scalars(select(Proposal).where(Proposal.thesis_id == tid)).one()
            r.fill_price, r.peak_price, r.filled_at, r.hold_until = o.filled_avg_price, o.filled_avg_price, o.filled_at, (p or {}).get("hold_until") or db.utcnow() + dt.timedelta(days=4, microseconds=123)
    return tid


@pytest.fixture
def account(world, monkeypatch):  # noqa: F811
    """A long under its stop, a short that costs a fee, a payer of dividends, the hedge, a trade that is over, a short that waits for its opening."""
    _, prices = world
    prices.update(VOO=500.0, LOSS=100.0, SHRT=50.0, DIVI=40.0, OVER=10.0, NEXT=20.0, MORE=30.0)
    day = dt.datetime.now(simbroker.NY).date()
    monkeypatch.setattr(market, "dividends", lambda s: [(day, 1.0)] if s == "DIVI" else [])
    monkeypatch.setattr(market, "bars", lambda *a, **k: [{"t": db.utcnow(), "o": 100, "h": 101, "l": 99, "c": 100.0 + i % 2, "v": 1e6} for i in range(80)])
    monkeypatch.setattr(borrow, "look", lambda s: (90.0, 500000) if s == "NEXT" else (20.0, 500000))
    monkeypatch.setattr(hedge, "_cfg", lambda: dict(enabled=True, symbol="VOO", ratio=1.0, min_change_pct=3.0))
    monkeypatch.setattr("tradebot.facts.no_buy", lambda s: [])
    monkeypatch.setattr(simbroker, "short_may_fill", lambda s: True)
    monkeypatch.setattr(telegram, "send_later", lambda *a, **k: None)

    class Noon(dt.datetime):
        @classmethod
        def now(cls, tz=None):
            return cls.combine(day, dt.time(13), simbroker.NY).astimezone(tz)
    monkeypatch.setattr(simbroker, "dt", types.SimpleNamespace(datetime=Noon, date=dt.date, time=dt.time, timedelta=dt.timedelta, UTC=dt.UTC))
    _bet("LOSS", "buy", 20, 90.0, 130.0, source="readers", order_checked=True)
    _bet("SHRT", "sell", 20, 60.0, 30.0, source="new_shares", max_borrow_fee_pct=40)
    _bet("DIVI", "buy", 30, 36.0, None, source="readers", out="2027-01-08", exits={"trail_atr": 2.5}, claim={"should": "sales rise by 2027-01-07", "by": "2027-01-07"}, telegram="private")
    _bet("OVER", "sell", 5, state="closed", kind="doubled", status="closed", source="doubled", p=dict(pnl_usd=12.5, exit_price=8.0, exit_reason="target", closed_at=db.utcnow() - dt.timedelta(days=1)))
    _bet("NEXT", "sell", 40, 24.0, 15.0, state="approved", source="doubled", enter="next_open", max_borrow_fee_pct=50)
    _bet("MORE", "buy", 5, state=None, source="insiders")
    _bet("OIL", "buy", 5, state=None, tier="watch")
    simbroker.SimBroker().submit_bracket("VOO", "sell", 3, None, None, "hedge-1")             # no proposal: only the holdings know it
    with session() as s:
        s.add(Prediction(ticker="DIVI", event="earnings", event_date=dt.date(2027, 1, 7), stage="predicted", payload={"thesis_id": 3, "tier": "small", "note": "long"}))
        for k, v in {"sim_borrow_date": (day - dt.timedelta(days=1)).isoformat(), "sim_borrow_paid": json.dumps({"SHRT": 1.25}), "sim_dividends": "{}", "tg_offset": "1234567890", "cfg:1": "the owner's note",
                     "rules_todo": json.dumps({"6": 1}), "sim_last_equity": "11000.0", "sim_last_equity_date": day.isoformat(), "sim_equity_now": "10900.0"}.items():
            db.kv_set(s, k, v)
    return prices


def _again(tmp_path, books=None):
    """The lost database, and the one that is built from what was public of it."""
    text = books or feed._line(feed.books())
    old = str(db._engine.url.database)
    db._engine.dispose()
    db.init_db(f"sqlite:///{tmp_path}/new.db")
    feed.restore_books(json.loads(text))
    return old, f"{tmp_path}/new.db", text


def test_every_value_comes_back(account, tmp_path):
    old, new, text = _again(tmp_path)
    was, now = _rows(old), _rows(new)
    assert was["sim_positions"] == now["sim_positions"] and was["sim_orders"] == now["sim_orders"] and len(was["sim_positions"]) == 4
    for t, blank in (("proposals", {"rationale", "decided_by"}), ("theses", {"evidence", "situation_snapshot", "meta"}), ("predictions", {"payload"})):
        assert was[t].keys() == now[t].keys()
        for k, r in was[t].items():
            short = blank | ({"mechanism", "checks"} if t == "theses" and r["ticker"] == "OVER" else set())
            assert {c: v for c, v in r.items() if c not in short} == {c: v for c, v in now[t][k].items() if c not in short}, (t, k)
    assert json.loads(now["theses"][3]["meta"]).keys() == {"source", "out", "exits", "claim"} and json.loads(now["predictions"][1]["payload"]) == {"thesis_id": 3, "tier": "small"}
    assert {k: v["value"] for k, v in was["kv"].items() if k not in ("tg_offset", "cfg:1")} == {k: v["value"] for k, v in now["kv"].items()}
    with session() as s:            # a JSON null is not nothing: every open idea counted as one whose outcome is known
        assert s.scalars(select(Thesis.id).where(Thesis.outcome.is_not(None))).all() == []


def test_nothing_of_the_owner_is_public(account):
    """Whoever approves an order in Telegram is written into it with the number of their account."""
    text = feed._line(feed.books())
    assert not [x for x in ("1234567890", "private", "the owner's note", "tg_offset", "cfg:") if x in text]
    assert {p["decided_by"] for p in json.loads(text)["proposals"]} == {"telegram"}


def _pass(prices, monkeypatch, caplog):
    for name, empty in (("_unsure", set()), ("_no_price", set()), ("_div_asked", {}), ("_fell", {})):
        monkeypatch.setattr(simbroker, name, empty)
    prices.update(LOSS=85.0, DIVI=39.0, SHRT=51.0)
    caplog.clear()
    main.trade_cycle()
    assert not [r.getMessage() for r in caplog.records if r.levelname == "ERROR"]
    with session() as s:
        orders = sorted((o.symbol, o.side, round(o.qty, 4), round(o.filled_avg_price, 6)) for o in s.scalars(select(simbroker.SimOrder)))
        kv = {k: db.kv_get(s, k) for k in ("sim_cash", "sim_borrow_date", "sim_borrow_paid", "sim_dividend_date", "sim_dividends", "sim_last_equity")}
        return {(p.id, p.symbol, p.state, p.exit_reason, p.note, p.stop_price, p.pnl_usd, p.hold_until) for p in s.scalars(select(Proposal))}, orders, kv, {p["symbol"]: p["qty"] for p in simbroker.SimBroker().positions()}


def test_the_rebuilt_account_trades_like_the_lost_one(account, tmp_path, monkeypatch, caplog):
    """A sale at the stop, the fee for a short, a dividend, the hedge, and a short whose shares have become too dear to borrow: with its limit forgotten the rebuilt bot sold it."""
    old, new, _ = _again(tmp_path)
    second = _pass(account, monkeypatch, caplog)
    db._engine.dispose()
    db.init_db(f"sqlite:///{old}")
    account.update(LOSS=100.0, DIVI=40.0, SHRT=50.0)
    first = _pass(account, monkeypatch, caplog)
    assert second == first
    states = {p[1]: p[2:5] for p in first[0]}
    assert states["LOSS"][:2] == ("closed", "stop") and states["NEXT"][0] == "canceled" and states["DIVI"][0] == "filled" and "NEXT" not in first[3]
    assert json.loads(first[2]["sim_borrow_paid"])["SHRT"] > 1.25 and "DIVI" in json.loads(first[2]["sim_dividends"])


def test_the_rebuilt_account_makes_no_trade_twice(account, tmp_path):
    """The rules look for their own ideas of the last weeks: without the finished ones the same doubled share was shorted once more. And a new idea must not get the number of an old one."""
    with session() as s:
        last = max(s.scalars(select(Thesis.id)))
    _again(tmp_path)
    assert scan._fade("OVER", dt.date.today(), "doubled") == []                  # it would ask for prices and lenders before anything else
    with session() as s:
        assert s.scalar(select(Prediction.id).where(Prediction.ticker == "DIVI", Prediction.stage == "predicted")) == 1      # or the same report was forecast, paid and bet on again
        s.add(t := Thesis(ticker="NEW", driver="d", mechanism="m", direction="long", probability=.6, expected_move_pct=1, horizon_days=1, tier="small"))
        s.flush()
        assert t.id == last + 1


def test_the_books_are_of_one_moment(account):
    """A sale between reading the trades and reading the cash. Not a fault: a guard for the line that begins the transaction."""
    sold, cash = [], simbroker.SimBroker().account()["cash"]

    def then_sell(conn, cursor, statement, *a):
        if "FROM proposals" in statement and not sold:
            sold.append("LOSS")
            simbroker.SimBroker().close_position("LOSS")
    event.listen(db._engine, "after_cursor_execute", then_sell)
    b = feed.books()
    assert sold and b["kv"]["sim_cash"] == cash and "LOSS" in {p["symbol"] for p in b["positions"]} and not [o for o in b["orders"] if o["client_order_id"].startswith("close-LOSS")]
    assert simbroker.SimBroker().account()["cash"] != cash


def test_a_year_of_trades_stays_small(account):
    """It goes out whole every half hour. 3,000 finished trades with their orders."""
    with session() as s:
        p, at = s.scalars(select(Proposal).where(Proposal.symbol == "OVER")).one(), db.utcnow() - dt.timedelta(days=200)
        r = {c.name: getattr(p, c.name) for c in Proposal.__table__.columns if c.name != "id"}
        s.add_all(Proposal(**r | {"client_order_id": f"tb-{i:020d}"}) for i in range(3000))
        s.add_all(simbroker.SimOrder(client_order_id=f"tb-{i:020d}", symbol="OVER", side="buy", qty=5, status="filled", filled_avg_price=10.0123, commission=.35, filled_at=at) for i in range(6000))
    sent = {}
    with pytest.MonkeyPatch.context() as m:
        m.setattr(feed, "get_settings", lambda: types.SimpleNamespace(github_feed_token="x", broker="sim"))
        m.setattr(feed, "status", dict)
        m.setattr(feed, "push", lambda files, *a: sent.update(files))
        feed.export_status()
    assert len(sent["books.json"]) < 3_000_000

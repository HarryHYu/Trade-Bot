"""Triage (Haiku, cheap, every item) -> Lead -> Research (Opus, web tools) -> Thesis.
A thesis is one driver plus the interrogation: every check gets a verdict, so post-mortems can say
exactly which check failed."""
from __future__ import annotations

import datetime as dt
import json
import logging
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import case, update

from .cards import COUNTS, STOPS, a_fact, date_in
from .config import get_settings
from .db import ArmedOrder, Decision, Item, Lead, Thesis, kv_get, kv_set, locked, log_decision, select, session, utcnow
from .knowledge import append_lesson, profile_context, with_counts
from .llm import NoAnswer, claude, outage
from .readers import FAILS, SHOULD, price_only

log = logging.getLogger(__name__)

TRIAGE_SYSTEM = """You triage raw items for a research-driven trading desk. The edge is noticing real-world
drivers before they are priced in, especially from niche communities and first-party data.

For each item decide:
- kind: witness (first-hand observation, original media, concrete specifics), analysis (interpretation of
  public info), recap_or_promo (rehash, course-selling, engagement bait), rumour (second-hand, no specifics),
  official (company/government/regulator), data (a metric reading).
- driver: one sentence naming the real-world thing and its mechanism (what is happening, who it touches), if any.
  Empty if there is none. Think things-first: a shortage, outbreak, viral product, collapse, ruling or data spike
  matters even if you cannot name a ticker.
- tickers: listed securities plausibly affected at first or second order (suppliers, buyers, competitors,
  substitutes, landlords, lenders), any exchange (e.g. MYR.AX, TBLD.L). May be empty.
- novelty 0-1: how unlikely it is that the market already knows. Mainstream wire coverage = low. Published days ago, or a new
  article about something that happened long ago: near 0.
- materiality 0-1: size of the effect relative to the affected company's business.
- urgency: now (breaking, confirmed, tradable today), soon, slow.
- direction: up or down for the first ticker if the driver clearly implies one, else unclear.
- odd_words: the few words of the item that do not fit, copied, 15 at most; else empty. What does not fit: something that should be there and is missing; that stopped or fell and nobody says why; two
  sides that say the opposite of each other; a number that cannot be right; a thing nobody would expect of this company, town or product.
- odd: true only if odd_words holds such words. Big is not odd: a war, an attack, an outbreak, a death toll, a bid or a record goes its own way through driver and materiality, and is false here, however
  unheard of. A small thing that does not fit INSIDE a big story is odd. This has nothing to do with worth: it goes to the scouts even if you see no company and no size. About one item in a hundred.
Be harsh. Most items are noise; noise gets materiality near 0. Never invent tickers. Prefer drivers measurable in first-hand data."""


NOTICE = """

This is a company's own notice to its stock exchange, first-hand, and seldom written about in English. Answer in English. The company's own holders have read it; so ask who ELSE it hits: a customer, supplier, rival,
lender or insurer, above all one listed in another country, and name it in tickers next to the company if you are sure of it. A form, a routine step or a small sum: materiality 0."""


class TriageOut(BaseModel):
    kind: Literal["witness", "analysis", "recap_or_promo", "rumour", "official", "data"]
    tickers: list[str]
    driver: str
    novelty: float = Field(ge=0, le=1)
    materiality: float = Field(ge=0, le=1)
    urgency: Literal["now", "soon", "slow"]
    reason: str
    direction: Literal["up", "down", "unclear"] = "unclear"
    odd_words: str = ""             # asked before `odd`, so that it quotes first and judges second: without the quote 86 of 100 "odd" items of 26 to 28 December were the war, the epidemic and the big AI news
    odd: bool = False


TIER_WEIGHT = {1: 1.0, 2: 0.8, 3: 0.7, 4: 0.45}
KIND_WEIGHT = {"official": 1.0, "data": 1.0, "witness": 0.9, "analysis": 0.6, "rumour": 0.35, "recap_or_promo": 0.0}


def triage_pending(limit: int = 200) -> int:
    s = get_settings()
    with session() as db:
        late = case((Item.published_at < utcnow() - dt.timedelta(hours=30), 1), else_=0)            # a search that has just been added brings hundreds of articles of last week: they wait behind this morning's news
        items = db.scalars(select(Item).where(Item.triaged.is_(False)).order_by(late, Item.observed_at).limit(limit)).all()
    made = 0
    discards: list[tuple] = []
    failed, answered = [], False
    for it in items:
        out = f"{it.published_at:%d %b %Y}" if it.published_at else "date unknown"
        body = (f"PUBLISHED: {out}, TODAY: {utcnow():%d %b %Y}\nSOURCE: {it.source} (tier {it.source_tier})\nTITLE: {it.title}\n"
                f"META: {json.dumps(it.meta, ensure_ascii=False)[:500]}\n\n{it.text[:6000 if it.source.startswith('sec/') else 3000]}" + NOTICE * it.source.startswith("notices/"))
        try:
            t = claude().parse("triage", s.triage_model, TRIAGE_SYSTEM, body, TriageOut, max_tokens=2000)
        except Exception as e:
            log.warning("triage failed on item %s: %s", it.id, e)
            failed.append((it.id, isinstance(e, (NoAnswer, ValueError)), getattr(e, "status_code", 0) == 400 and not outage(e), str(e)))       # 400 is also "no credit left"
            continue
        answered = True
        priority = t.novelty * t.materiality * TIER_WEIGHT.get(it.source_tier, 0.4) * KIND_WEIGHT[t.kind]
        t.odd = t.odd and len(t.odd_words.strip().encode()) >= 5        # bytes: "撤回" (withdrawn) is a whole quote in two signs
        with session() as db:
            row = db.get(Item, it.id)
            row.triaged, row.triage = True, t.model_dump()
            # Ticker-less drivers are kept too: the collator and the research sessions trace the links.
            if t.odd or t.driver and priority >= (0.12 if t.tickers else 0.2):       # what is odd is kept whatever it seems to be worth, also when nobody can say yet what drives it
                db.add(Lead(item_id=it.id, tickers=t.tickers, theme=t.driver or (it.title or t.reason)[:300], signal_kind=t.kind,
                            priority=priority, urgency=t.urgency, summary=t.reason))
                made += 1
            elif t.driver and t.tickers and priority >= 0.05:
                discards.append((t.tickers[0], t.direction, priority, t.driver, t.reason))
    _give_up([(i, why) for i, paid, refused, why in failed if paid or refused and answered])      # not when the API takes nobody's question
    _track_discards(discards)
    return made


_failed: dict[int, int] = {}


def _give_up(failed: list[tuple[int, str]], tries: int = 3) -> None:
    """An item that never gets a usable answer (refused, cut off) was asked about, and paid, every five minutes for ever, and two hundred of them kept everything newer from being read."""
    for i, why in failed:
        _failed[i] = _failed.get(i, 0) + 1
        if _failed[i] >= tries:
            with session() as db:
                row = db.get(Item, i)
                row.triaged, row.triage = True, {"failed": why[:200]}
                log_decision(db, "triage_failed", i, why=why[:200])
            _failed.pop(i)


def _track_discards(discards: list[tuple], per_day: int = 30) -> None:
    """Paper-track the best of what Haiku threw away (a driver and a ticker, but below the bar), capped per day."""
    from . import ledger
    from .db import kv_get, kv_set
    key = f"haiku_discards:{utcnow():%Y-%m-%d}"
    with session() as db:
        used = int(kv_get(db, key, "0"))
    for tk, d, pr, driver, reason in sorted(discards, key=lambda x: -x[2])[: max(per_day - used, 0)]:
        implied = {"up": "long", "down": "short"}.get(d)
        if ledger.reject(tk.upper(), implied, "haiku", f"priority {pr:.2f} below bar: {reason}", driver):
            used += 1
    with session() as db:
        kv_set(db, key, str(used))


RESEARCH_SYSTEM = """You are the research lead of a small, disciplined trading desk that takes LOTS of trades on drivers
acting NOW. The model trade: a real-world driver is visibly happening (a game exploding, an outbreak spreading, a
shortage biting), the market has not fully priced it, and the stock reprices over days to a few weeks. Buy as it
starts, ride it while it holds, sell when it fades. A thesis only counts if the driver is already observable today
and the repricing is underway or likely within about six weeks; put that in horizon_days. Ideas that need a future
event months away (next quarter's launch, a 2027 product) are not theses here: opportunity cost is the enemy. You are given a lead: a possible
real-world driver for a security. Your job is to find out whether ONE clear driver exists and whether it will
go through to the price, and to say so honestly. Most leads die here; that is correct.

Method:
1. State the driver as a mechanism: what is happening, the channel into the company's reported numbers or
   valuation, rough size relative to the business, and timeline. If you cannot, there is no thesis.
2. Corroborate. Search primary sources first (company, filings, government, raw data), then established
   reporting, then independent first-hand witnesses. Reposts of one original are one source.
3. Interrogate the driver against the company's current situation. Answer every check with a verdict:
   - real_and_size: is it real, and is it big enough to matter for this company?
   - noticed: has the market already got it? (coverage, price move since it began, options, analyst notes). If the driver
     is public data (player counts, app ranks, prices) and the stock already re-rated on it, the confirming announcement
     is no reason by itself, to buy or to sell: compare the price with broker targets and the move since the data first showed.
   - transmission: does it actually reach the reported numbers/price, and when?
   - reversal: will it fade or reverse before the catalyst?
   - override: is a bigger force acting on this company that swamps it?
   - reaction: when the market does see it, how will it interpret it? For binary events (FDA, court, licence) weigh the
     record (advisory votes, prior rejections, rescue changes to the filing): they are rarely coin flips. For results
     days: a price that slid or climbed over the month before says nothing either way (26,000 cases since 2022), judge by the leading data.
   Then the desk's own count: name the line of WHAT WE COUNTED that fits this kind of event, size of company and daily swing, by its name, or write "none fits". If the line says that
   nothing usually happens, or the opposite of your idea, give the fact (with number or date) that is true here and was not true of those cases. Without one it is a watch, however good the story.
4. Name the catalyst that forces repricing, and the kill criteria that would prove you wrong.
5. List what the desk should keep watching for this driver (monitor): news search queries and specific URLs
   (status pages, trackers, regulator pages) whose changes would confirm or kill it.
6. If the verdict is watch (not yet, but could be), arm it: give up to 3 concrete triggers that would turn it into a
   trade, each checkable by a machine. Price triggers: a level (in the stock's own currency) with the direction to trade; the trade is made at the first price above/below it while the
   exchange is open, nobody waits for the close: set the level so that a short dip or spike does not reach it. Event triggers: 2-4 keywords that would all appear in the headline of the news that fires it
   (e.g. "CoreWeave", "loan", "pulled"), with the direction. A price trigger trades automatically at small size; an
   event trigger sends the idea straight back to you for a fast check. Do not arm ideas you would never trade.

Rules from the desk's look-back at 409 past ideas (each one was checked against the cases where it would have hurt):
- Open the filing and its press-release exhibit before judging it. Never reject as "no terms", "unknown" or "unverified" without
  naming the document you opened and quoting its key number.
- "Priced in" is a claim about numbers: the last close before the news and the price now (fact sheet), after-hours included,
  against what the driver is worth. It is never a reason when no full session has closed since the news.
- List every dated event in the next six weeks for the company, its partner and its biggest holder. A date is not a direction,
  and no date is not a rejection.
- If a drug company or its partner has a trial result or a regulator's decision due while we would hold, do not trade older news
  on it. Trade only the event itself, sized for a 50% gap.
- Share issues, conversions, share-paid deals: divide new and issuable shares by shares outstanding (fact sheet). Over 50% and not
  yet all delivered, never reject the short as priced in; only borrow cost, volume or squeeze risk can stop it.
- Before a short on funding stress, list cash, undrawn credit and money just raised against debt due, spending and deal payments.
  Covered: drop the short. Not covered: expect a share sale and avoid longs.
- An idea, long or short, that reaches THIS company as the supplier, customer, lender, landlord or owner of the company in the news needs the affected
  share of its own sales, loans or profit from a filing. Under 10%: drop it and look at the most exposed company. Not found after opening its latest annual report: keep
  the idea, write "size not found" with the document you opened, and list it as unverified (it can then only be a small position). Such reasons came true before the price had them in 1 of 23 cases, against 30 of 115 for events at the company itself. A rival needs
  no such share: say which product or market the two compete in and, if you can find it, how much of its sales that is.
- Takeovers: confirm the bid is live, then today's offer value, the gain to it, the fall to the pre-bid price and the next decision
  date. Skip if the gain does not justify the fall.
- If this desk already ruled on the name (fact sheet), say what is new since then.

What years of US prices say about the next five sessions, against similar stocks. Start from these and say why this case differs:
- A stock that stood still while its closest relatives rose 5%+ in a week does not catch up (21,500 cases since 2021: +0.1%, t 0.7), and one that held up while they
  fell does not follow them down. "It has not moved yet" is no edge in an obvious link. Name what the market has not seen or has misread.
- After a results day, up or down, small or big: no further drift that held up. The first reaction is not a reason by itself.
- Buying after a big run loses: -3% after +25% in a day, -3% after +50% in five days, -12% after a double. So does buying after a trading halt for
  moving too fast, up or down (-9 to -10%), after a reverse split (-5 to -10%) or, in stocks that swing 6%+ a day, after a filing to issue new shares (-3 to -6%) or a resale
  prospectus (-2 to -3%). A notice that it breaks a listing rule: -2 to -4%.
- Insiders buying on the open market and forward splits: nothing that held up on their own.

MANDATORY DILIGENCE before any tier above watch. Do these from primary sources, not headlines, and
fill every diligence field. If you cannot verify one, say "unverified" and the thesis caps at small.
- filings: every filing since the last results (8-K, 10-Q, 13D/13G, Form 4, proxy). Who is buying, who is
  agitating, what changed.
- earnings quality: was the last profit or beat real, or from one-offs (accounting releases, gains)?
- product scope: exactly what the product is cleared/approved/licensed for, and where it can be sold
  (label limits, which regulators, which markets).
- buyer channel: who actually pays, and are they allowed to buy it (procurement lists, tenders,
  contracts databases). A real driver with no buyer is not revenue.
- materiality: the driver's plausible revenue against the company's revenue and market value, in numbers.
- competition: who else can serve the same demand right now.
- consensus and guidance: what is already expected, and whether guidance was set before the driver.

Use the security profile and situation provided; they hold what the desk has learned. Write a concise
research note, then end with this block. Fill in every line with your honest estimate even when the verdict is watch or
no thesis: a missing or zero number is scored as a zero and the idea is lost.
VERDICT
- has_thesis: yes (you would trade it today), watch (no trade today, but one of your triggers would make it one) or no (neither)
- ticker, security type, direction (long or short; your best lean if there is no thesis)
- probability: chance the driver goes through to the price, 0 to 1
- expected_move_pct: size of the move if it does, in percent
- horizon_days: calendar days until most of that move should be done
- what should happen: who does what and how much, so that a stranger can check it, by which date (within six weeks), and the chance of that from 0 to 1, whatever the price
  does. Also when there is no thesis: every idea is followed.
- if there is no thesis, what stops it: moved, too_small, old, wrong_company, covered, not_true, swamped or odds, and the fact or number behind it with its date.
  "Probably priced in" is no reason; "up 14% in the two sessions since 22 December and the contract is worth 5%" is one
- next 5 sessions: long or short against the market, calibrated probability (0.5 = no view), move in percent if right
- checks: real_and_size, noticed, transmission, reversal, override, reaction, each pass, concern or fail with the reason
- catalysts, kill criteria, triggers, monitor, and the diligence items you could not verify"""


class Check(BaseModel):
    name: Literal["real_and_size", "noticed", "transmission", "reversal", "override", "reaction"]
    verdict: Literal["pass", "concern", "fail"]
    reasoning: str


class Diligence(BaseModel):
    filings_reviewed: str = Field(description="filings since last results and what they show")
    earnings_quality: str
    product_scope: str = Field(description="exact label/clearance/licence limits and markets")
    buyer_channel: str = Field(description="who pays and whether they can buy it; evidence")
    materiality: str = Field(description="driver revenue vs company revenue and market cap, in numbers")
    competition: str
    consensus_and_guidance: str
    unverified: list[str] = Field(description="diligence items that could not be verified")


class Trigger(BaseModel):
    kind: Literal["price", "event"]
    direction: Literal["long", "short"]
    op: Literal["close_above", "close_below", "none"] = Field(default="none", description="for a price trigger: above or below the level")
    level: float | None = None
    keywords: list[str] = Field(default_factory=list)
    description: str
    expires_days: int = 30


class ThesisOut(BaseModel):
    model_config = ConfigDict(json_schema_extra=lambda form: form["required"].extend(("watch", "triggers")))        # what has a default may be left out by the model, and a watch left out is a "no"
    has_thesis: bool = Field(description="true only if the note would trade it today")
    watch: bool = Field(default=False, description="true if the note says watch: no trade today, but one of its triggers would make it one. false if it is a trade, and false if the idea is thrown out")
    ticker: str
    security_type: str = Field(description="e.g. consumer-gaming, energy-commodity, biotech-binary")
    driver: str
    mechanism: str
    direction: Literal["long", "short"]
    probability: float = Field(ge=0, le=1, description="probability the driver goes through to price")
    expected_move_pct: float = Field(description="expected move if it goes through, positive number")
    horizon_days: int
    direction_5d: Literal["long", "short", "not stated"] = "not stated"
    p_beat_5d: float = Field(default=0.5, ge=0, le=1, description="probability of beating the market over the next 5 sessions in direction_5d")
    exp_move_5d_pct: float = 0
    checks: list[Check]
    catalysts: list[str]
    kill_criteria: list[str]
    hedge_idea: str
    monitor: list[str] = Field(default_factory=list, description="news search queries or URLs to keep watching for this driver")
    triggers: list[Trigger] = Field(default_factory=list, description="armed triggers for a watch verdict (see the note's section 6)")
    diligence: Diligence
    situation_updates: list[str] = Field(description="new forces acting on the company to add to its situation doc")
    should_happen: str = Field(default="", description="what will happen if the idea is right: who, what, how much; not the share price")
    by_date: str = Field(default="", description="YYYY-MM-DD by which it will be seen")
    p_happens: float = Field(default=0, description="chance that it happens by then, 0 to 1")
    stop_kind: Literal[tuple(STOPS)] = Field(default="none", description="if there is no thesis, what stops it: " + "; ".join(f"{k} = {v}" for k, v in STOPS.items()))
    stop_fact: str = Field(default="", description="the fact or number behind that, with its date")
    count_says: Literal[(*COUNTS, "not stated")] = Field(default="not stated", description="what the desk's own count of such events says about the direction, as the note has it: " + "; ".join(f"{k} = {v}" for k, v in COUNTS.items()))
    this_time: str = Field(default="", description="if that count says nothing or the opposite: the fact, with number or date, that makes this case different")
    summary: str


class Numbers(BaseModel):
    direction: Literal["long", "short"]
    probability: float = Field(gt=0, lt=1, description="chance the driver goes through to the price")
    expected_move_pct: float = Field(gt=0, description="size of the move in percent if it does")
    horizon_days: int = Field(ge=1)


def fill_numbers(out: ThesisOut, note: str) -> ThesisOut:
    """A note without a probability or a move used to be stored as zero, which can never become a trade (81 of the first
    95 theses). The researcher is asked again, for the numbers only."""
    if not (out.has_thesis or out.watch) or (out.probability > 0 and out.expected_move_pct > 0 and out.horizon_days > 0):
        return out
    try:
        n = claude().parse("thesis_numbers", get_settings().research_model,
                           "You wrote this research note but left out the numbers. Give your honest estimate of each from the "
                           "note's own evidence. A weak idea gets a low probability, not a zero.", note[-16000:], Numbers, max_tokens=1500)
    except Exception:
        log.exception("no numbers for %s", out.ticker)
        return out
    return out.model_copy(update=n.model_dump())


class Rest(BaseModel):
    should_happen: str = Field(description=SHOULD)
    by_date: str = Field(description="YYYY-MM-DD: the day by which it will be seen, within six weeks")
    p_happens: float = Field(ge=0, le=1, description="calibrated chance that it happens by then, whatever the price does")
    kill_criteria: list[str] = Field(description=f"one to three, each: {FAILS}")
    stop_kind: Literal[tuple(STOPS)] = Field(description="if the note has no thesis, what stops it: " + "; ".join(f"{k} = {v}" for k, v in STOPS.items()))
    stop_fact: str = Field(description="the fact or number behind that, with its date, from the note; empty if the note has a thesis or holds no such fact")
    count_says: Literal[tuple(COUNTS)] = Field(description="what the desk's own count of such events (the note names the line) says about the note's direction: " + "; ".join(f"{k} = {v}" for k, v in COUNTS.items()))
    this_time: str = Field(description="if the count says nothing or the opposite: the fact, with its number or date, that is true here and was not true of the usual case. Empty if there is none; a good story is none")


def against_our_count(out: ThesisOut) -> bool:
    """A trade in a kind of event that, by our own count, does nothing or the opposite, and nobody can say what is different this time."""
    return (out.has_thesis or out.watch) and out.count_says in ("nothing", "against") and not a_fact(out.this_time)


def holes(out: ThesisOut) -> list[str]:
    """What the verdict leaves open. The same list for every idea."""
    L = []
    trade = out.has_thesis or out.watch and bool(out.triggers)         # a watch is asked like a trade: its price trigger trades without another word from the researcher, and what stops it is kept nowhere
    if len(out.should_happen.strip()) < 20 or price_only(out.should_happen):
        L.append("what should happen, other than this share's price")
    if not date_in(out.by_date):
        L.append("by which date")
    if trade and all(price_only(x) for x in out.kill_criteria):
        L.append("what would show that the reason is wrong, other than this share's price")
    if not trade and not (out.stop_kind != "none" and a_fact(out.stop_fact)):
        L.append("what stops it, with the fact or number")
    if trade and (out.count_says == "not stated" or against_our_count(out)):
        L.append("what our own count of such events says, and what is different here if it says nothing or the opposite")
    return L


def fill_rest(out: ThesisOut, note: str) -> ThesisOut:
    """Of the first 383 ideas 65 never said what should happen, so nobody could tell later whether they were right. The researcher is asked once more, for that only."""
    if not (open_ := holes(out)):
        return out
    try:
        r = claude().parse("thesis_rest", get_settings().research_model, f"Today is {utcnow():%Y-%m-%d}. You wrote this research note but left something open: {'; '.join(open_)}. Fill in the form from the "
                           "note's own evidence. Do not change its verdict.", note[-16000:], Rest, max_tokens=2500)
    except Exception:
        log.exception("%s: the verdict keeps its holes", out.ticker)
        return out
    new = {k: v for k, v in r.model_dump().items() if v and not (k == "kill_criteria" and not all(price_only(x) for x in out.kill_criteria)) and not (k.startswith("stop_") and out.has_thesis)
           and not (k == "count_says" and out.count_says != "not stated") and not (k == "this_time" and a_fact(out.this_time))}      # what the note said stands
    return out.model_copy(update=new)


def _claim(out: ThesisOut) -> dict:
    """What we said would happen: an idea is judged by this, not by the price."""
    return dict(should=out.should_happen[:300], by=str(date_in(out.by_date) or ""), p_happens=round(out.p_happens, 3)) if out.should_happen else {}


def tier_for(t: ThesisOut) -> str:
    """Conviction tier. Big requires every check to pass: independent confirmation, not crowded.
    Short-term desk: anything expected to take longer than max_hold_trading_days is watch only."""
    if t.watch and (t.has_thesis or t.triggers):         # until 29 December 2026 the form knew only yes and no: a "no" with triggers was thrown out and the triggers never armed, a "yes" with "no trade today" could be bought
        return "watch"
    if not t.has_thesis:
        return "none"
    from .config import load_yaml as _ly
    max_days = _ly("strategy.yaml").get("max_hold_trading_days", 10)
    if t.horizon_days > max_days * 7 / 5:
        return "watch"
    verdicts = {c.name: c.verdict for c in t.checks}
    if "fail" in verdicts.values():
        return "watch"
    capped = bool(t.diligence.unverified)  # any unverified diligence item caps conviction at small
    ev = t.probability * t.expected_move_pct - (1 - t.probability) * t.expected_move_pct * 0.5
    concerns = sum(v == "concern" for v in verdicts.values())
    if not capped and ev >= 12 and concerns == 0 and len(verdicts) == 6:
        return "big"
    if not capped and ev >= 6 and concerns <= 1:
        return "standard"
    if ev >= 3:
        return "small"
    return "watch"


DILIGENCE_USD = 5.0       # what a full run costs, 4 to 8 dollars. On 1 and 2 December three runs a day left nothing for any other group


def _today() -> dt.datetime:
    return utcnow().replace(hour=0, minute=0, second=0, microsecond=0)


def diligence_budget_left() -> bool:
    """Full runs only; a run counts when it starts, because a broken one costs as much. Opus's own share for a day hardly ever holds the price of
    one, and only 2 of its first 99 calls were big enough to need it, so it may take what the day has left, except the readers' share. Switched off since 29 December 2026
    (full_diligence in strategy.yaml); an idea without it is at most small."""
    from . import budget
    from .config import load_yaml as _ly
    if not (_ly("strategy.yaml").get("full_diligence") or {}).get("enabled", True):
        return False
    with session() as db:
        n = len(db.scalars(select(Decision.id).where(Decision.kind == "diligence_started", Decision.ts >= _today())).all())
    return n < get_settings().max_diligence_per_day and budget.left() - max(budget.left("readers"), 0) >= DILIGENCE_USD


def _diligence(brief: str, ref: str, fast: bool = False) -> dict:
    """Written down before it runs, and after two that broke off no third: a run that breaks off half way has cost its dollars too."""
    from . import diligence
    kind = "fast_diligence_started" if fast else "diligence_started"
    with session() as db:
        if _tries(db, ref, kind) >= 2:
            raise RuntimeError(f"diligence of {ref} broke off twice")
        log_decision(db, kind, ref)
    out = diligence.run(brief, fast=True) if fast else diligence.run(brief)
    with session() as db:
        log_decision(db, kind.replace("started", "finished"), ref)
    return out


def _tries(db, ref: str, kind: str = "diligence_started") -> int:
    """How many broke off: for a stock in the last week, for a thesis (its number) ever."""
    since = dt.datetime.min if ref.isdigit() else utcnow() - dt.timedelta(days=7)
    count = lambda k: len(db.scalars(select(Decision.id).where(Decision.kind == k, Decision.ref == ref, Decision.ts >= since)).all())
    return count(kind) - count(kind.replace("started", "finished"))


TIERS = ["watch", "small", "standard", "big"]


def _judged(direction: str, dil: dict) -> str:
    """The tier after diligence. A judge who sees the trade the other way round has not confirmed it."""
    if dil["verdict"].get("direction", direction) == direction:
        return dil["final_tier"]
    dil["cap_reasons"] = [*(dil.get("cap_reasons") or []), "the judge sees it the other way round"]
    return "watch"


def _movers_context() -> str:
    from .ledger import movers_digest
    md = movers_digest()
    out = f"\n\nWHAT HAS REALLY MOVED STOCKS BEFORE (desk's movers bank; each line comes from one single case unless it gives a number of cases: a place to look, not a rule):\n{md}" if md else ""
    from pathlib import Path
    ext = Path(get_settings().knowledge_dir) / "external_factors.md"
    if ext.exists():
        out += ("\n\nEXTERNAL FACTORS THAT SWAMPED CORRECT THESES BEFORE (size and time entries with these in mind):\n"
                + "\n".join(l for l in ext.read_text().splitlines() if l.startswith(("- What swamped", "- Look for")))[-2000:])
    return out


def _first_out(item: Item) -> dt.datetime | None:
    """When the news came out. A shortlisted idea carries the date of the flags it was built on, not of the moment it was picked."""
    if item.source != "evaluator":
        return item.published_at
    at = (item.meta or {}).get("news_at")
    return dt.datetime.fromisoformat(at) if at else None


def _fact_sheet(ticker: str, item: Item) -> str:
    from . import facts
    try:
        said = facts.sheet(ticker, _first_out(item))
        return said.replace("last close before the news", "last close before we wrote this idea down") if item.source == "watch_recheck" else said
    except Exception:
        log.exception("fact sheet failed for %s", ticker)
        return ""


def clean(text: str) -> str:
    """A news feed's text without its markup, which is often longer than the text. The text of a filing has none, and its "p<0.001" is no tag: everything behind it was cut off."""
    import re
    return " ".join(re.sub(r"</?(?:[A-Za-z!][^>]*>?|$)|&#?\w+;", " ", text or "").split())


def _behind(item: Item, room: int = 6000) -> str:
    """What came in and made the evaluator pick this: its own words name the source, but the text we have of it never reached the researcher, who then could not open the filing."""
    ids = ((item.meta or {}).get("candidate") or {}).get("from_leads") or []
    with session() as db:
        rows = [i for lid in ids[:4] if (l := db.get(Lead, lid)) is not None and (i := db.get(Item, l.item_id)) is not None]
    rows = [(i, t) for i in rows if (t := clean(i.text)) and t[:60] != (i.title or "")[:60]]
    return "".join(f"\n\nWHAT CAME IN [{i.source}] {i.title or ''}, {f'published {i.published_at:%d %B %Y, %H:%M} UTC' if i.published_at else 'publication date unknown'}\n{i.url or ''}\n{t[:room // len(rows)]}" for i, t in rows)


def shorter(note: str, n: int) -> str:
    """A long note without its middle: the verdict with its numbers and triggers stands at the end."""
    return note if len(note) <= n else f"{note[:n // 2]}\n[... the middle is left out ...]\n{note[-n // 2:]}"


MAX_TRIES = 4


def put_back(lead_id: int, api_down: bool = False) -> None:
    """An idea whose research broke off (API error, restart) goes back in the queue, behind the ones not tried yet."""
    with session() as db:
        lead = db.get(Lead, lead_id)
        if lead is not None and lead.status == "researching":
            lead.notes = f"{lead.notes or ''} interrupted{' (API down)' * api_down}".strip()
            tries = lead.notes.count("interrupted") - lead.notes.count("interrupted (API down)")        # or the first hiccup after an outage would end it
            lead.status = "new" if tries < MAX_TRIES or api_down else "failed"      # an API that is down says nothing about the idea; after QUEUE_HOURS it goes on a card
            log_decision(db, "research_interrupted", lead_id, tries=tries)


def recover() -> None:
    """After a restart: whatever was being researched when the bot stopped."""
    with session() as db:
        ids = list(db.scalars(select(Lead.id).where(Lead.status == "researching")))
    for lid in ids:
        put_back(lid)


def research_lead(lead_id: int, fast: bool = False) -> int | None:
    try:
        return _research_lead(lead_id, fast)
    except Exception as e:
        put_back(lead_id, outage(e))
        raise


def _extract(note: str) -> ThesisOut:
    """The note cost Opus most of a dollar; a broken answer from the cheap model must not throw it away."""
    for last in (False, False, True):
        try:
            return claude().parse(
                "thesis_extract", get_settings().triage_model,
                f"Extract the research note's conclusion into the schema exactly as the note states it. Do not add judgement. Today is {utcnow():%d %B %Y}; a last day (by_date) without a year is the next one after it.",
                note, ThesisOut, max_tokens=6000)
        except Exception:
            if last:
                raise
            log.warning("could not read the research note, trying again", exc_info=True)
    raise AssertionError


def _research_lead(lead_id: int, fast: bool = False) -> int | None:
    s = get_settings()
    saved = f"research_note_{lead_id}"
    with session() as db:
        # Three jobs can reach for the same emergency (the fast lane, the queue, the trigger that fired): the first one has it.
        if not db.execute(update(Lead).where(Lead.id == lead_id, Lead.status == "new").values(status="researching")).rowcount:
            return None
        lead = db.get(Lead, lead_id)
        item = db.get(Item, lead.item_id)
        note = kv_get(db, saved, "")
    ticker = lead.tickers[0]
    from . import market
    from .facts import dated
    first = _first_out(item)
    when = dated(first) if item.source != "watch_recheck" else f"Now: {utcnow():%d %B %Y, %H:%M} UTC."
    px = []
    for tk in lead.tickers[:4]:
        try:
            snap = market.snapshot(tk)
            if first:
                snap["move_since_item_pct"] = market.move_since(tk, first)
            px.append(snap)
        except Exception:
            px.append({"symbol": tk, "error": "no price data"})
    user = (f"{when}\nLEAD (priority {lead.priority:.2f}, {lead.signal_kind}, urgency {lead.urgency}):\n{lead.theme}\n\n"
            + (f"WHY IT CANNOT WAIT, from the model that passed it on: {lead.summary.replace('..', '.')}\n\n" if lead.signal_kind == "emergency" and lead.summary and item.source != "armed_trigger" else "")
            + f"ORIGINAL ITEM [{item.source}, tier {item.source_tier}] {item.title or ''}\n{item.url or ''}\n{item.text[:14000 if item.source in ('armed_trigger', 'watch_recheck') else 8000]}{_behind(item)}\n\n"
            f"CANDIDATE TICKERS: {', '.join(lead.tickers)}\n"
            f"PRICE ACTION (use for the 'noticed' check; a big move since the item means the market may have it):\n"
            f"{json.dumps(px, default=str)}\n\n{_fact_sheet(ticker, item)}\n\n{profile_context(ticker)}{_movers_context()}")
    if not note:                # written by an earlier try that broke off afterwards
        note = claude().research("research_fast" if fast else "research", s.research_model, with_counts(RESEARCH_SYSTEM), user,
                                 effort="medium" if fast else s.research_effort, max_searches=8 if fast else 15)
        with session() as db:
            kv_set(db, saved, note)
    out = fill_rest(fill_numbers(_extract(note), note), note)
    tier = tier_for(out)
    if tier in ("small", "standard", "big") and against_our_count(out):
        log.info("%s: only watched, our count of such events says '%s' and the note names no fact that is different", out.ticker, out.count_says)
        tier = "watch"
    dil = None
    if fast and tier in ("small", "standard", "big"):
        brief = (f"{when}\nTICKER {out.ticker}, {out.direction}. BREAKING DRIVER: {out.driver}\nMECHANISM: {out.mechanism}\n"
                 f"FIRST-PASS NOTE:\n{shorter(note, 8000)}")
        try:
            dil = _diligence(brief, out.ticker.upper(), fast=True)
            tier = min(_judged(out.direction, dil), "small", key=TIERS.index)  # fast lane enters small
        except Exception:
            log.exception("fast diligence failed for lead %s", lead_id)
            tier = "watch"
    elif tier in ("small", "standard", "big") and diligence_budget_left():
        brief = (f"{when}\nTICKER {out.ticker} ({out.security_type}), {out.direction}.\nDRIVER: {out.driver}\n"
                 f"MECHANISM: {out.mechanism}\nCATALYSTS: {'; '.join(out.catalysts)}\n"
                 f"FIRST-PASS NOTE:\n{shorter(note, 12000)}")
        try:
            dil = _diligence(brief, out.ticker.upper())
            tier = _judged(out.direction, dil)
        except Exception:
            log.exception("diligence failed for lead %s; capping at small", lead_id)
    if dil is None:
        tier = min(tier, "small", key=TIERS.index) if tier in TIERS else tier       # nobody has checked it
    elif (v := dil["verdict"]).get("direction", out.direction) == out.direction:
        out.probability, out.expected_move_pct, out.horizon_days = v["probability"], v["expected_move_pct"], v["horizon_days"]
    with session() as db:
        lead = db.get(Lead, lead_id)
        lead.resolved_at = utcnow()
        lead.notes = note
        kv_set(db, saved, "")
        if tier == "none":
            lead.status = "dismissed"
            log_decision(db, "lead_dismissed", lead_id, reason=out.summary)
            dismissed = True
        else:
            dismissed = False
    if dismissed:
        from . import cards, ledger
        fact = a_fact(out.stop_fact) and out.stop_kind != "none"
        ledger.reject((out.ticker or ticker).upper(), out.direction, "opus", f"{STOPS[out.stop_kind]}: {out.stop_fact}. {out.summary}" if fact else out.summary, out.driver or lead.theme,
                      lead_id=lead_id, **_claim(out))
        if not fact:                    # thrown out on an impression: two readers get to answer the same questions as for every other find
            try:
                cards.add(out.ticker or ticker, out.direction, {"what": out.driver or lead.theme, "source": item.url or "", "seen": f"{first:%Y-%m-%d}" if first else "", "link": out.mechanism,
                                                                "size": out.diligence.materiality, "against": out.summary}, "opus", 3, lead_id=lead_id)
            except Exception:
                log.exception("lead %s did not get on a card", lead_id)
        _recheck_done(item, None)
        return None
    with session() as db:
        lead = db.get(Lead, lead_id)
        th = Thesis(lead_id=lead_id, ticker=clean_ticker(out.ticker, lead.tickers), security_type=out.security_type,
                    driver=out.driver, mechanism=out.mechanism, direction=out.direction,
                    probability=out.probability, expected_move_pct=out.expected_move_pct,
                    horizon_days=out.horizon_days, tier=tier, checks=[c.model_dump() for c in out.checks],
                    catalysts=out.catalysts, kill_criteria=out.kill_criteria, summary=out.summary,
                    situation_snapshot=profile_context(out.ticker), evidence=[{"item": item.id, "note": shorter(note, 20000)}],
                    meta={"hedge_idea": out.hedge_idea, "call_5d": [out.direction_5d, out.p_beat_5d, out.exp_move_5d_pct], "diligence": out.diligence.model_dump(),
                          "diligence_run": dil, "fast": fast, "news_at": first and first.isoformat(), "full_diligence_done": bool(dil) and not fast, "claim": _claim(out),
                          "count_says": out.count_says, "this_time": out.this_time[:300]})
        db.add(th)
        lead.status = "thesis" if tier != "watch" else "watch"
        db.flush()
        log_decision(db, "thesis_opened", th.id, tier=tier, ticker=th.ticker, summary=out.summary,
                     cap_reasons=(dil or {}).get("cap_reasons"))
        if dil:
            log_decision(db, "diligence_run", th.id, ticker=th.ticker, final_tier=tier, fast=fast)
        tid = th.id
    _recheck_done(item, tid)
    try:                                    # bookkeeping: whatever goes wrong here must not cost the trade
        for u in out.situation_updates:
            append_lesson(out.ticker, out.security_type, "situation", u)
        from . import sources as reg
        for m in out.monitor[:5]:
            kind = "web_page" if m.startswith("http") else "news_query"
            reg.add(kind, m, ticker=out.ticker, reason=f"thesis {tid}: {out.driver[:120]}", added_by="research")
    except Exception:
        log.exception("notes on thesis %s could not be filed", tid)
    try:
        if tier == "watch" and out.triggers:
            from . import armed
            armed.arm(tid, [t for t in out.triggers if t.kind != "price" or not against_our_count(out) and not armed.true_already(th.ticker, t)])      # a price is no fact that makes this case different
    except Exception:
        log.exception("triggers of thesis %s could not be armed", tid)
    from . import recorder
    recorder.on_thesis(tid)
    return tid


RECHECK_DAYS, STALE_DAYS = 5, 14


def recheck_watch() -> int:
    """Watch ideas don't just sit there: after five days they go back to Opus with the old note, so that a trigger that fired (a report, a
    data release, a price move) turns into a trade or a closed idea. One a day, before every new pick, best first: those the price already
    agrees with. The old thesis stays open until that is done; without a turn within two weeks it is closed as stale."""
    from . import market
    now = utcnow()
    with session() as db:
        for th in db.scalars(select(Thesis).where(Thesis.tier == "watch", Thesis.status == "open", Thesis.opened_at < now - dt.timedelta(days=STALE_DAYS))):
            th.status, th.closed_at = "closed", now
            log_decision(db, "watch_stale", th.id, ticker=th.ticker, reason=f"no re-check within {STALE_DAYS} days")
        checks = db.execute(select(Lead, Item.external_id).join(Item, Item.id == Lead.item_id).where(Item.source == "watch_recheck")).all()
        for lead, ref in checks:
            if lead.status == "new" and (th := db.get(Thesis, int(ref.split("-")[1]))) and (th.meta or {}).get("rechecked") and th.closed_at:
                lead.status, lead.resolved_at = "expired", now
        if any(l.status in ("new", "researching") or l.status in RULED and l.resolved_at and l.resolved_at >= _today() for l, _ in checks):
            return 0
        rows = [(t.id, t.ticker, t.direction, t.opened_at) for t in db.scalars(select(Thesis).where(
            Thesis.tier == "watch", Thesis.status == "open", Thesis.opened_at < now - dt.timedelta(days=RECHECK_DAYS))) if not (t.meta or {}).get("rechecked")]
    moved = {}
    for tid, tk, direction, opened in rows:
        try:
            moved[tid] = (market.move_since(tk, opened) or 0) * (1 if direction == "long" else -1)
        except Exception:
            if no_prices_at_all():
                return 0
            moved[tid] = 0
    for tid, tk, *_ in sorted(rows, key=lambda r: -moved[r[0]]):
        try:
            if untradable(tk):              # among others: a senior model ruled on this stock again in the meantime
                continue
        except Exception:
            continue
        with session() as db:
            th = db.get(Thesis, tid)
            waits = [f"{o.direction}: {o.description} ({o.status})" for o in db.scalars(select(ArmedOrder).where(ArmedOrder.thesis_id == tid))]
            claim = (th.meta or {}).get("claim") or {}
            item = Item(source="watch_recheck", source_tier=2, external_id=f"recheck-{tid}", title=f"Re-check watch: {tk}",
                        text=f"WATCH THESIS #{tid} from {th.opened_at:%Y-%m-%d}, re-check whether its trigger fired.\n"
                             f"DRIVER: {th.driver}\nCATALYSTS: {'; '.join(th.catalysts or [])}\n"
                             f"KILL: {'; '.join(th.kill_criteria or [])}\nTRIGGERS SET THEN: {'; '.join(waits) or 'none'}\n"
                             + (f"WE SAID WOULD HAPPEN: {claim['should']} (by {claim.get('by') or 'no date'})\n" if claim.get("should") else "")
                             + f"EARLIER NOTE:\n{shorter((th.evidence or [{}])[0].get('note') or '', 6000)}",
                        published_at=th.opened_at, triaged=True)
            db.add(item)
            db.flush()
            db.add(Lead(item_id=item.id, tickers=[tk], theme=f"Re-check: {th.driver}", signal_kind="evaluated",
                        priority=1.0, urgency="soon", summary="watch re-check"))
            th.meta = (th.meta or {}) | {"rechecked": now.isoformat()}
        return 1
    return 0


def _recheck_done(item: Item, new_id: int | None) -> None:
    """Opus has ruled on an old watch idea: a new thesis with its own triggers takes its place, or nothing does."""
    if item.source != "watch_recheck":
        return
    with session() as db:
        old = locked(db, Thesis, int(item.external_id.split("-")[1]))
        if old is None or old.tier != "watch":          # its price trigger fired meanwhile: it is a trade now
            return
        old.status, old.closed_at = "closed", old.closed_at or utcnow()
        for o in db.scalars(select(ArmedOrder).where(ArmedOrder.thesis_id == old.id, ArmedOrder.status == "armed")):
            o.status, o.note = "cancelled", f"re-check: replaced by thesis #{new_id}" if new_id else "re-check: idea dropped"
        log_decision(db, "watch_rechecked", old.id, ticker=old.ticker, new_thesis=new_id)


def clean_ticker(raw: str, fallback: list[str] | None = None) -> str:
    """'CRWV (PRIMARY), NBIS (SECONDARY)' -> 'CRWV'; a name with no symbol falls back to the lead's first ticker."""
    import re
    for tok in re.split(r"[\s,;/()]+", (raw or "").upper()):
        if re.fullmatch(r"[A-Z0-9]{1,6}([.][A-Z]{1,2})?|[A-Z]{2,5}-USD", tok) and tok not in {"PRIMARY", "SECONDARY", "TICKER", "NOT", "STATED", "NOTE", "IN"}:
            return tok
    return (fallback or ["UNKNOWN"])[0].upper()


def untradable(ticker: str, since: dt.datetime | None = None, least: float | None = None) -> str | None:
    """Why a ticker should not get Opus research: researched in the last days (or after `since`), or too small/illiquid to trade (`least` = dollars a day, if not the usual ones).
    Raises when prices are missing for another reason than that the symbol does not exist: that says nothing about the idea."""
    from .config import load_yaml as _ly
    from . import market
    cfg = _ly("strategy.yaml").get("research_filter", {})
    from . import facts
    seen = facts.last_look(ticker, since or utcnow() - dt.timedelta(days=cfg.get("dedupe_days", 5)))
    # A filing that arrived after our last look reopens the name; the same story on the same facts does not.
    if seen and not facts.new_since(ticker, seen):
        return f"already researched within {cfg.get('dedupe_days', 5)} days and nothing filed since"
    try:
        b = market.bars(ticker, "3mo")
    except Exception as e:
        if "unknown symbol" not in str(e):
            raise
        return "no price data"
    if len(b) < 15:
        return "no price data"
    if b[-1]["c"] < cfg.get("min_price", 1.0):
        return f"price {b[-1]['c']:.2f} below floor"
    try:
        from .simbroker import fx_to_usd
        k = fx_to_usd(ticker)
    except Exception:
        k = 1.0
    dv = sum(x["c"] * x["v"] for x in b[-20:]) / 20 * k
    if dv < (least or cfg.get("min_dollar_volume_usd", 2_000_000)):
        return f"illiquid: ~${dv / 1e6:.1f}M traded a day"
    return None


def no_prices_at_all() -> bool:
    """Whether it is the price source that is down, or only this one stock that has none."""
    from . import market
    try:
        market.chart("SPY", range="1d")
        return False
    except Exception:
        return True


class Outage(RuntimeError):
    """No prices for anybody: nothing is judged, dropped or paid for until they are back."""


def _refused(lead_id: int) -> bool:
    """Whether this waiting idea cannot be worked on now: for good (then it leaves the queue), or because just this stock has no prices today."""
    with session() as db:
        lead = db.get(Lead, lead_id)
        item, tk, theme = db.get(Item, lead.item_id), lead.tickers[0].upper(), lead.theme
    try:                    # a trigger is there to look at a known idea again, but only once
        why = untradable(tk, since=lead.created_at) if item.source == "armed_trigger" else untradable(tk)
    except Exception:
        if no_prices_at_all():
            raise Outage from None
        return True
    if why:
        from . import ledger
        with session() as db:
            row = db.get(Lead, lead_id)
            if row.status != "new":
                return True
            row.status, row.notes, row.resolved_at = "filtered", why, utcnow()
        ledger.reject(tk, None, "filter", why, theme, lead_id=lead_id)
        _recheck_done(item, None)
    return bool(why)


RULED = ("dismissed", "thesis", "watch")
QUEUE_HOURS = 20          # an idea nobody got to by then goes to the two readers, who cost a tenth
DAY_COSTS = 0.1           # and until then a day of waiting costs it one step of the evaluator's priority


def _queue(*kinds: str) -> list[int]:
    """What waits for Opus: emergencies, then the day's re-check, then the picks, best and freshest first. A pick that broke off goes behind
    the ones not tried yet, an emergency only after the second time, a re-check never (it keeps the next one waiting)."""
    now = utcnow()
    with session() as db:
        q = select(Lead, Item.source).join(Item, Item.id == Lead.item_id).where(Lead.status == "new")
        rows = [x for x in db.execute(q.where(Lead.signal_kind.in_(kinds)) if kinds else q).all() if x[0].tickers]
        rows.sort(key=lambda x: (x[1] != "watch_recheck" and max(0, (x[0].notes or "").count("interrupted") - (x[0].signal_kind == "emergency")),
                                 x[0].signal_kind != "emergency", x[1] != "watch_recheck",
                                 DAY_COSTS * (now - x[0].created_at).total_seconds() / 86400 - x[0].priority))
        return [l.id for l, _ in rows]


def expire_queue() -> int:
    """Ideas that waited too long for Opus go on a card for the two readers: they were Sonnet's best of the day, and its lesser ones get there at once. They stay on the scoreboard:
    the evaluator's pick was recorded when it was made. Re-checks have their own limit."""
    from . import cards
    with session() as db:
        old = db.execute(select(Lead, Item).join(Item, Item.id == Lead.item_id).where(
            Lead.status == "new", Lead.signal_kind.in_(["evaluated", "emergency"]), Item.source != "watch_recheck",
            Lead.created_at < utcnow() - dt.timedelta(hours=QUEUE_HOURS))).all()
        left = []
        for r, it in old:
            r.status, r.resolved_at = "expired", utcnow()
            c, day, tr = (it.meta or {}).get("candidate") or {}, _first_out(it), it.triage or {}         # an unknown day stays empty and is looked up: the day of the pick is not the day of the news
            tk = (r.tickers or [""])[0]
            lean = {"up": "long", "down": "short"}.get(tr.get("direction") or "", "unclear") if tk in (tr.get("tickers") or [])[:1] else "unclear"      # the direction is that of the first company named
            left.append((r.id, tk, c.get("direction_lean") or lean, {"what": r.theme or it.title or "", "source": it.url or "", "seen": f"{day:%Y-%m-%d}" if day else "",
                                                                     "link": c.get("why_now") or r.summary or "", "settles": c.get("should_happen") or ""}))
    for lid, tk, lean, found in left:
        try:
            cards.add(tk, lean, found, "sonnet", 3, lead_id=lid)
        except Exception:
            log.exception("lead %s waited in vain and did not get on a card", lid)
    return len(old)


def research_top(n: int = 2) -> list[int]:
    """Opus deep dives on what waits, within the research budget and the daily cap."""
    from . import budget
    s = get_settings()
    expire_queue()
    with session() as db:
        fast = set(db.scalars(select(Decision.ref).where(Decision.kind == "fast_lane", Decision.ts >= _today())))      # these have their own cap
        done_today = [i for i in db.scalars(select(Lead.id).where(Lead.resolved_at >= _today(), Lead.status.in_(RULED))) if str(i) not in fast]
        urgent = set(db.scalars(select(Lead.id).where(Lead.status == "new", Lead.signal_kind == "emergency")))
    room = min(n, s.max_research_per_day - len(done_today))
    done, started = [], 0
    for lid in _queue(*(["evaluated", "emergency"] if s.job_on("evaluate") else [])):
        if started >= room or budget.left_now("research") <= 0:
            break
        try:
            with session() as db:
                if db.get(Lead, lid).status != "new":       # the fast lane has put it on a card or taken it while the one before was researched
                    continue
            if _refused(lid):
                continue
            started += 1
            tid = research_lead(lid, fast=True) if lid in urgent else research_lead(lid)
            if tid:
                done.append(tid)
        except Outage:
            log.warning("no prices: research waits")
            break
        except Exception as e:
            log.exception("research failed on lead %s: %s", lid, e)
            break                       # most likely the API: the others wait for the next cycle
    return done


CHECKED = "emergency_checked"


def _new_emergencies(cfg: dict) -> None:
    """Sonnet's look at urgent Haiku flags, once per story: one flag per stock, none for a stock whose emergency is already waiting or in work,
    and none within six hours of the last look unless Haiku finds the new flag more important."""
    import anthropic
    from . import budget, evaluate
    from .llm import BudgetExceeded
    with session() as db:
        busy = {tk.upper() for l in db.scalars(select(Lead).where(Lead.signal_kind == "emergency", Lead.status.in_(["new", "researching"]))) for tk in l.tickers[:1]}
        rows = db.scalars(select(Lead).where(Lead.status == "new", Lead.signal_kind.not_in(evaluate.QUEUED),
                                             Lead.urgency.in_(cfg.get("urgency", ["now"])),
                                             Lead.priority >= cfg.get("min_priority", 0.25),
                                             Lead.created_at >= utcnow() - dt.timedelta(hours=2))
                          .order_by(Lead.priority.desc()).limit(20)).all()
        looked: dict[str, float] = {}
        for l in db.scalars(select(Lead).where(Lead.created_at >= utcnow() - dt.timedelta(hours=6), Lead.notes.contains(CHECKED))):
            for tk in l.tickers[:1]:
                looked[tk.upper()] = max(l.priority, looked.get(tk.upper(), 0))
    flags: dict[str, list[Lead]] = {}
    for r in rows:
        if r.tickers and CHECKED not in (r.notes or ""):
            flags.setdefault(r.tickers[0].upper(), []).append(r)
    if not flags or budget.left() <= 0:       # a cent each, on the day's money: it must not fall silent because the half-hourly ranking has used up its share
        return
    ask, seen = [], []
    for tk, same in flags.items():
        try:
            if tk not in busy and same[0].priority > looked.get(tk, 0) and not untradable(tk):
                ask.append(same[0].id)
            seen += [r.id for r in same]
        except Exception:                       # no prices: looked at again on the next pass
            if no_prices_at_all():
                raise Outage from None

    def mark(on: bool) -> None:
        with session() as db:
            for lid in seen:
                row = db.get(Lead, lid)
                row.notes = f"{(row.notes or '').replace(CHECKED, '')} {CHECKED if on else ''}".strip()
    mark(True)                                  # before asking: a question that costs money and fails is not asked again every three minutes
    try:
        if ask:
            evaluate.emergency_check(ask)
    except (anthropic.APIError, BudgetExceeded):
        mark(False)                             # nothing was asked
        raise


def fast_lane() -> list[int]:
    """Emergency lane. Haiku flags that look urgent get a quick Sonnet check ("is this a genuine, tradable, not-yet-priced
    emergency?"); confirmed emergencies go straight to Opus (fast research + 3-agent diligence, small size), without waiting for the
    30-minute cycle. Has its own daily cap; tradability filter first, so no Sonnet or Opus spend on junk. An emergency for which
    there is no money or no place left stays first in the queue."""
    from .config import load_yaml as _ly
    from . import budget
    cfg = _ly("strategy.yaml").get("fast_lane", {})
    if not cfg.get("enabled", True):
        return []
    done = []
    expire_queue()
    try:
        _new_emergencies(cfg)
        for lid in _queue("emergency"):
            with session() as db:
                if "interrupted" in (db.get(Lead, lid).notes or ""):       # tried again with the queue, every half hour and not every three minutes
                    continue
                used = set(db.scalars(select(Decision.ref).where(Decision.kind == "fast_lane", Decision.ts >= _today())))
            if budget.left("research") <= 0 or len(used | {str(lid)}) > cfg.get("max_per_day", 4):
                break
            if _refused(lid):               # looked at again before each: two flags can be about one story
                continue
            with session() as db:
                log_decision(db, "fast_lane", lid)
            tid = research_lead(lid, fast=True)
            if tid:
                done.append(tid)
    except Outage:
        log.warning("no prices: the fast lane waits")
    except Exception:
        log.exception("fast lane failed")       # what it worked on is back in the queue
    return done


def followup_diligence() -> int:
    """Open fast-lane theses get the full 8-specialist review afterwards. If it caps them at watch, the thesis is
    killed and manage_exits sells. If it confirms standard or big, the tier is raised for any add-on proposal."""
    from . import facts
    n = 0
    with session() as db:
        rows = [t for t in db.scalars(select(Thesis).where(Thesis.status == "open")).all()
                if (t.meta or {}).get("fast") and not (t.meta or {}).get("full_diligence_done") and _tries(db, str(t.id)) < 2
                and t.tier in ("small", "standard", "big")]   # a watch idea has no trade to review
    for th in rows:
        if not diligence_budget_left():
            break
        first = (th.meta or {}).get("news_at")
        brief = (f"{facts.dated(dt.datetime.fromisoformat(first) if first else None)}\nTICKER {th.ticker} ({th.security_type}), {th.direction}.\n"
                 f"DRIVER: {th.driver}\nMECHANISM: {th.mechanism}")
        try:
            dil = _diligence(brief, str(th.id))
            tier = _judged(th.direction, dil)
        except Exception:
            log.exception("followup diligence failed %s", th.ticker)
            continue
        with session() as db:
            t = locked(db, Thesis, th.id)
            t.meta = (t.meta or {}) | {"full_diligence_done": True, "followup_diligence": dil}
            if tier == "watch":
                t.status, t.closed_at = "killed", utcnow()
                log_decision(db, "thesis_killed", t.id, reason="full diligence capped at watch", caps=dil["cap_reasons"])
            else:
                t.tier = tier
            log_decision(db, "diligence_run", t.id, ticker=t.ticker, final_tier=tier, followup=True)
        n += 1
    return n

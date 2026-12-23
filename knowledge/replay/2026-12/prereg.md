# Blind replay of every idea, 27 Nov to 22 Dec 2026: rules fixed before scoring

Written and committed before any replay decision was scored.

**Cases.** 876 ticker cases (one ticker, 5-day window) from 3,177 mentions across all layers. 517 were tradable on the day
(price floor, $2M/day traded, 30+ sessions of history). 359 were not and are reported separately.

**Information.** Each packet holds only what was public at the decision time: idea text, explorer reports already on file,
headlines published earlier, and prices up to the last *finished* session on that exchange. The decision time is the first
Sonnet pick if there was one, else the first mention. The desk's own verdicts and rejection reasons are left out.

**Two arms, same packets, separate agents.** *Desk*: the live Opus instructions word for word, then the live `tier_for` gate.
*Trader*: must name its best direction and a calibrated probability for every case. Agents get no outcomes and are told to use
nothing but the packets; their tool calls are audited afterwards and any case touched by a peek is thrown out.

**Trades.** Enter at the next session's open. Primary result: benchmark-relative return after 5 sessions. Secondary: 10 sessions
and the bot's own stop, trail and time-stop. Costs 0.1% a side above $50M/day traded, 0.3% below. Cases with fewer than 3
sessions of later prices are not scored yet.

**Comparisons.** Every arm is compared with: the opposite direction on the same names, always short, always long, and the lean
Sonnet gave. Ranges come from resampling whole days and themes, because many ideas are one bet repeated.

**Tuning split.** Rules may be changed using cases decided before 10 Dec 2026. Cases from 10 Dec on are the test and are looked
at once per final candidate.

**Success** is judged first on whether the stated reason was right (hindsight review), and only second on price.

## Added before any earnings decision was made: earnings test

Every US stock trading $5M+ a day that filed an 8-K with Item 2.02 between 27 Nov and 22 Dec (130). *Before* arm: decide at the
last close before the report; scored on the next session's close against SPY. *After* arm: decide at the close of the first
session after it, enter at the next open; scored after 5 sessions against SPY (minimum 3). Compared with the opposite side,
always long, always short, and (after arm) simply following or fading the first day's move. Costs 0.2% round trip. Past reactions,
headlines and prices only; no analyst consensus table and no options prices, so this is a floor on what the bot would know.

## Confirmation test, written before any of its cases were built or run

The first replay suggested one rule: two independent *trader* runs see the same packet, and the desk trades only when **both say
trade in the same direction**. That rule was chosen after seeing its results, so it is tested on ideas nobody has replayed:
everything the bot collected from 28 Oct to 26 Nov 2026. Cases: triaged items with a tradable ticker, best 30 a day by the bot's own
triage priority, one case per ticker per 5 days, decision time = when the bot saw the item. SEC filings are opened (the live
bot now does this) using only text filed by then. Same prompt, same model, same packet format, same 5-session score, same
costs. Batches never mix entry days.

**Passes if** the agreed trades have a mean above zero and the 90% range from resampling days stays above zero. If the mean is
positive but the range includes zero, the rule goes live at the smallest size only. If the mean is negative, it does not go live.

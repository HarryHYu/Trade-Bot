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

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

### Result of the confirmation test (scored 23 Dec 22:08 UTC, after both decision files were pushed)

175 of 578 ideas were agreed trades: right 61%, mean +1.99% over 5 sessions against the benchmark after costs, median +2.95%, 90%
range -1.0 to +4.1. Positive but the range includes zero, so by the rule above it goes live at the smallest size only. With the
live limit (no shorts of stocks under $5 or under $20M a day): n=142, 58%, +1.48%, range -0.4 to +2.9. Ideas neither reader would
trade: 48%, -0.1%. On a $10k account at 0.25% risk: +$377, doing the opposite -$649, S&P 500 -5.6%.

Seen afterwards, so not yet evidence: nearly all of the gain came from **company results filings** (n=89, 63%, +2.5%, range +0.5 to
+4.0); other ideas made nothing (n=53, 49%, -0.3%); small caps bought long lost (n=35, 43%, -2.4%).

## Second confirmation test: results filings only (written before its cases were built or run)

Hypothesis: two readers who read the actual results release, within hours of it, and both say trade the same way at the next open, make
money over 5 sessions. Cases: every 8-K with Item 2.02 in the bot's raw data from 28 Oct to 10 Dec whose company trades $20M+ a day at $5+
and was not in either earlier test or the earlier after-earnings test. If more than 720 qualify, a random 720 (seed 11). Same prompt, packet, model and
score. **Passes if** the agreed trades' 90% range (worse of resampling by day and by theme) is above zero; then results trades may
use standard size. Otherwise they stay at the smallest size.

### Result of the second confirmation test (scored 23 Dec 22:24 UTC, after both decision files were pushed)

294 of 720 were agreed trades: right 58%, mean +1.95% against SPY after costs, median +1.86%, 90% range +0.2 to +3.2. **By the letter of
the rule above this passes. It is not being used to raise the size**, because a comparison I should have put in the rule fails:

| 5 sessions | Mean |
|---|---|
| Agreed trades against SPY | +1.95% |
| **Buying all 720 against SPY** | **+2.11%** |
| Agreed trades against the average of the cases entered the same day (before costs) | +0.4%, range -0.9 to +1.6 |
| Ranking all 720 by how bullish the readers were | no relation to what happened (rank correlation 0.02, noise 0.06) |

Large companies that reported in those two weeks beat a falling S&P 500 as a group. The readers were 88% long, so they rode that. No picking skill was shown.

The same comparison on the two earlier tests does show skill: 28 Oct to 26 Nov, agreed trades beat the same-day average by +2.5% (range +0.1 to +4.5),
rank correlation 0.17 (noise 0.07); December, +6.4% (+2.3 to +11.7), rank correlation 0.12 (noise 0.09), though the rule was chosen on December.

So: the earlier remark that "nearly all of the gain came from company results filings" did not repeat (all results at $20M+ a day pooled over both tests:
rank correlation 0.04, noise 0.06). Results filings lose their place at the front of the readers' queue and everything stays at the smallest size.

**For every later test:** the pass mark is the agreed trades against the average of all cases entered the same day, after costs, not only against an index.

Seen afterwards: with the bot's own stop and trail the same 294 trades made about nothing (-0.1% each, not counting the market), against +1.35% for simply
holding five sessions. A 1.5-ATR stop is inside the noise of a results week.


### The rule against the new pass mark, on the tests already done

Each trade against the average of all cases entered the same day, after costs, single results capped at 20% either way, live limits on shorts applied:

| | 28 Oct to 26 Nov news | December news | 720 results |
|---|---|---|---|
| Both readers trade the same way (live rule) | n=142, +2.0% (+0.8 to +3.1) | n=57, +1.6% (-0.4 to +3.7) | n=290, +0.1% (-1.0 to +1.1) |
| Only one of them needs to | n=189, +1.0% (0.0 to +2.1) | n=101, 0.0% | n=378, +0.2% |
| Both, and average stated chance 55% or more | n=92, +2.6% (+1.2 to +4.1) | n=22, +3.2% (+0.1 to +6.3) | n=239, +0.2% |

Two readers beat one. The 55% line was found by looking, so it is only a candidate: it is to be tested on live reads from 24 Dec on, not switched on now.

## Third confirmation test: news ideas only (written 24 Dec, before any reader saw a case)

Question: is the readers' edge on news ideas real, and is it more than a simple price pattern? Before this test the two earlier news sets were checked against
eight plain price facts (volatility, traded value, 1/5/20/60-day moves, distance from the high, share price). About a third of the edge was the readers
avoiding cheap, wild stocks; the rest held up on the 28 Oct to 26 Nov set (t = 2.9) and not clearly on December (t = 1.0).

**Cases.** Every triaged item in the bot's raw data from 28 Oct to 16 Dec with a tradable ticker, without results filings and without any name used in an earlier
test within five days: the best 40 a day by triage score, one per name per 5 days. 1,117 cases in 195 batches, sealed in `news_test_cases.json`.

**Readers.** Same model, prompt and packet as the live bot, run twice (A and B), no other tools than reading their one file.

**Score.** Each trade both readers want, in the same direction, with the live limits on shorts: return over 5 sessions minus the average return of all cases entered the
same day, minus costs, single trades capped at 20% either way.

**Passes if** the 90% range from resampling days is above zero, **and** the readers' ranking still predicts returns with the eight price facts held fixed (t above
1.65). Both: reader trades on news may use standard size. Only the first: smallest size. Mean below zero: readers are switched off for new trades.

**Also reported, fixed now:** trades where the average stated chance is 55% or more against the others; the uncapped mean; longs and shorts; the two halves of the period.

## Market hedge (24 Dec, worked out on the two used news sets, so not a test result)

The agreed trades that can really be placed are mostly long (net 79% of the money in Oct to Nov, 68% in December). Sum of trade returns in percent, equal size, after costs:

| Set | No hedge | Short the home index against each trade |
|---|---|---|
| 28 Oct to 26 Nov | +96, daily swing 56, worst fall 192 | +218, daily swing 26, worst fall 79 |
| December | +196, daily swing 40, worst fall 134 | +196, daily swing 36, worst fall 90 |

The better return in Oct to Nov is luck (the market fell); the smaller swings are the point: the skill is in choosing between stocks, so the account should not also bet
on the market. Live since 24 Dec as one VOO position against all reader trades together (`hedge.py`).

`scoreboard.py` now scores every live read the same way as these tests. It gave the same number as the test script on 58 of 60 cases; the other two came from
a different home index, now the same map.

## Addendum to the third test (24 Dec, still before any of its reads were opened): size and cut-off

A $10,000 account pays at least $1 per order, so a 1.5% position loses about 1.3% to fees both ways and 20 positions of 5% lose 0.4%. On the two used news sets,
20 slots of 5%, best stated chance first, made +1.9% and +1.4% per trade after fees; with only trades of an average chance of 55% or more, +2.4% and +2.9% (against the
average idea of the day). Decisions tied to the third test:

1. **Cut-off 55%** goes live if, in the third test, agreed trades at 55% or more have a mean above the agreed trades under 55%, and a 90% range above zero.
2. **Size:** if the test passes on both counts, reader positions become 5% of the account each, 20 slots, strongest first. If only the first count passes,
   the present size (0.5% of the account at the wide stop, about 3% positions) stays. If the mean is below zero, readers stop opening trades.
3. **Trend rule:** the bot halves longs while SPY is under its 50-day average. On the used sets the readers' longs did at least as well then (+2.7% and +1.6% against
   the average idea of the day; +0.3% when SPY was above it). With the market hedged the rule has no purpose, so it is dropped for reader trades unless in the third
   test their longs under the average are below zero.

## Third test: result (24 Dec)

Decisions were locked and pushed (commit 90e38b3) before scoring; no reader opened anything but its own file. 1,093 of 1,117 cases could be scored, 29 trading days.

| | trades | right | mean after costs, against the average case of the day | 90% range |
|---|---|---|---|---|
| **Agreed live trades (the rule)** | 202 | 50% | **+0.10%** | -0.94 to +1.08 |
| stated chance 55% or more | 112 | 49% | -0.03% | -1.4 to +1.1 |
| stated chance under 55% | 90 | 51% | +0.27% | -1.1 to +1.6 |
| longs / shorts | 168 / 34 | 50% / 50% | -0.02% / +0.73% | |

Rank correlation +0.068 (t 2.2; with the eight price facts held fixed t 2.2).

**Not passed.** The ranking is a little better than chance, but too weak to pay for trading. So: no larger size, no 55% cut-off (the stronger ideas did no better), and the
+2.0% of the first unseen set was partly luck. The trend rule would be dropped by the letter of rule 3 (longs under the average made +0.18%); it is kept, because dropping
it would double the size of trades that just failed a test.

**A clue, found afterwards and therefore not evidence:** ideas with a company filing to read did better than headline ideas in both sets (trades +1.9% and +0.9% against
+2.1% on 17 trades and -0.2% on 143). This gets its own test below.
The clue did not survive a second look: without results filings, trades on filings made +0.0% (36) and +0.6% (57). No separate test was run for it.

**All unseen agreed live trades together** (28 Oct to 26 Nov news, results filings, third test): 634 trades, 53% right, **+0.51% each after costs against the average idea of the
day, 90% range -0.10 to +1.09**. This is the number to quote for the readers, not the +2.0% of one set.

## Fourth test: a different kind of second reader (24 Dec, written before any of these reads exist)

**Why.** On the used ideas of 28 Oct to 26 Nov, four more readers were tried. The two Opus readers rank ideas almost identically (rank correlation 0.94), so "both must agree" is
nearly one opinion counted twice. Sonnet and Haiku, with the same instructions, ranked the ideas as well (rank correlation with the outcome +0.22 and +0.20 against +0.17 and
+0.16) and more independently (0.50 to 0.66 with the others). Trades of Opus and Sonnet agreeing: 122, +3.8% against +2.9% for the Opus pair. That stretch was kind to every
reader, and these were picked from about thirty combinations, so it proves nothing yet.

**Test.** Sonnet, Haiku and a day-ranking Opus (sees all ideas of a day together) read the 1,117 ideas of the third test, blind, same instructions as before. Opus's own reads of these ideas are
known and failed (+0.10%). Scoring as in the third test.

1. **Main question: Opus (reader A) and Sonnet must agree.** It replaces the Opus pair on the live bot if its trades average more than the Opus pair's on these ideas **and** its rank
   correlation (mean of both signed chances) is at least 2 standard errors above zero. It counts as a proven edge only if the mean after costs has a 90% range above zero.
2. Second question: does the average of Opus, Sonnet and Haiku rank ideas better than the Opus pair (+0.068)?
3. Third question: long the best fifth, short the worst fifth of each day-ranking file: above zero after costs?

If 1 fails, the live readers stay as they are. If no arm is above zero, the readers' live trades are cut back further instead.


### Result (24 Dec): not passed

1,093 ideas could be scored. Decisions and script were locked first (`decisions_news4_*.json`, `score_news4.py.txt`).

| Trades both want | Trades | Right | After costs | 90% range |
|---|---|---|---|---|
| Opus A + Opus B (known) | 202 | 50% | +0.10% | -0.94 to +1.08 |
| **Opus A + Sonnet** | 110 | 51% | +0.48% | -0.70 to +1.74 |
| Best fifth and worst fifth of each day | 340 | 49% | +0.13% | -0.58 to +0.79 |

1. Better than the pair, but the rank correlation (+0.064) is 1.9 standard errors above zero, not 2. **Not passed: the live readers stay as they are.** No proven edge either way.
2. Opus, Sonnet and Haiku together rank no better than the Opus pair (+0.060 against +0.068).
3. The day-ranking adds nothing.

Haiku was the worst reader here (+0.020 alone; its agreed trades with Opus lost 1.2%), after looking fine on the used ideas. Six readers, four sets: whatever they can see in the news is worth very little
after costs in this stretch. More reader variants on the same ideas would only be fishing. The live scoreboard decides from here.

## Fifth test: the readers' shorts in volatile stocks (24 Dec, written before any case was built or read)

**Why.** Splitting the used trades by direction showed something the pooled number hides: shorts both readers wanted made +2.6% each after costs against the average idea of the day (150, 60% right), +5.5% in stocks that swing 4% or more a day (61), +0.7% in
calmer ones. Longs made nothing. It was found by looking, in trades already scored, so it proves nothing.

**Cases.** Company filings (8-K, 6-K, 10-Q, S-1, S-3, 424B, 425, 13D) accepted from 28 October to 16 December 2026 by US-listed stocks that swing 4%+ a day, trade $10M+ a day and cost $3+, that never came up in an earlier test (no case on the same stock
within five days) and that no fixed rule (halted, doubled, new shares) was banning at the time: those are shorted without a reader. One case per stock per week. About 500.
Two blind Opus readers, same instructions as before, up to 9 cases per file. There is no note from a cheaper model, only the filing, headlines and prices.

**Main question.** Shorts both want, entered at the next open and held five sessions, after costs, capped at 20%, against the average case of the same day (which is itself a volatile stock with a fresh filing). **Pass:** at least 40 trades and a 90% range
(days drawn at random) above zero.

**What follows.** Pass: the live readers' shorts in such stocks go up one size step and their longs stay at the smallest. Range below zero: the readers stop shorting. Anything else: nothing changes. Also reported, without consequences: longs, all shorts
of stocks above $20M a day and $5 (what the live bot may short), rank correlation.

### Result of the fifth test (24 Dec): not passed, three trades short

497 filings, both readers, no peeking, decisions locked before scoring (commit 741c120). 487 could be scored, 33 days.

| | Trades | Right | After costs | 90% range |
|---|---|---|---|---|
| **Shorts both want** | 37 | 70% | **+4.32%** | +1.44 to +7.08 |
| of those, stocks the live bot may short ($20M+ a day, $5+) | 20 | 80% | +5.51% | +2.29 to +8.65 |
| Longs both want | 96 | 59% | +0.79% | -1.01 to +2.36 |
| All both want | 133 | 62% | +1.78% | +0.22 to +3.11 |

Rank correlation +0.119 (2.6 standard errors). The rule asked for 40 trades and there were 37, so by the letter nothing changes. It is the best result any reader test has had, and it repeats what the used trades showed (+2.6%, +5.5% in volatile stocks).

## Sixth test: the same shorts again, on headlines (24 Dec, written before any case was built or read)

**Cases.** Stocks the live bot may short: swing 4%+ a day, $20M+ a day, $5+, listed in the US. From each, days between 28 October and 16 December 2026 are drawn at random (fixed seed), at least ten days apart, not within five days of any case of an earlier
test (the fifth included) and not under a fixed rule. Decision time is 12:00 UTC before the open. A case needs at least one headline from the 48 hours before it. It shows headlines and prices only, no filing. About 800 cases, up to 9 per file, two blind Opus
readers, same instructions.

**Main question and pass mark as in the fifth test:** shorts both want, five sessions from the next open, after costs, capped at 20%, against the average case of the same day; at least 40 trades and a 90% range above zero. **What follows** is also the same: pass, the live
readers' shorts in such stocks go up one size step; range below zero, the readers stop shorting; anything else, nothing changes. The fifth and sixth together are reported, without consequences.

### Result of the sixth test (24 Dec): not passed, by a hair

749 of 754 cases could be scored. Neither reader looked at anything outside its file.

| | Trades | Right | Mean after costs | 90% range |
|---|---|---|---|---|
| **Shorts both want (main question)** | 40 | 55% | **+1.70%** | -0.03 to +3.51 |
| Longs both want | 150 | 49% | -0.65% | -1.88 to +0.62 |
| All both want | 190 | 51% | -0.16% | -1.22 to +1.00 |

The range had to be above zero and is not, so **nothing changes: the readers' shorts keep their size.** Fifth and sixth together, as announced: shorts +2.96% (77 trades, 62% right, range +1.38 to +4.59), longs -0.09% (246, range -1.28 to +1.08).
On filings the shorts made +4.3%, on headlines +1.7%: a filing gives the reader something the price does not yet show, a headline mostly does not.

## The seventh test is the live one (fixed 24 Dec, before the first live reader trade)

Every live short of the readers from 24 December on, in a stock that swings 4%+ a day, scored as above from the ledger. The first look is when 40 have run their five sessions, not earlier. 90% range above zero: one size step up. Below zero: the readers stop shorting.
Anything else: one second look at 80 trades, and that one is final. **The longs get the same rule at 80 and 160 trades.** The five sets of unseen cases gave 732 long trades and +0.36% each, with a range that includes zero, so a range that still includes zero at 160 live trades ends the readers' longs.

**Changed on 24 Dec at 01:50 UTC, before the first live reader trade (first run 07:25 UTC): what the readers get to read, not how they are judged.** Going through the raw items of 8 to 22 December, triage's priority let about one filing a day by a stock swinging 4%+ (and trading $20M+, at $5+) into the 40 ideas the readers
take. The fifth test had 14 a day. The live test would have needed most of a year for its 40 shorts. Such filings (8-K, 6-K, since the last opening bell, not under a fixed rule) now go first, at most 6 of the 10 ideas of a run; 9 qualified on 23 December. The number of ideas a day, the instructions, the sizes and the pass marks stay.
The daily review shows both live tests on lines of their own.
**Made exact on 24 Dec, before the first live read:** "live" means that the order was filled; an idea both readers agreed on but that was not traded (no shares to borrow, places full, chasing) does not count, nor does a second trade in a stock
within the five sessions of the first, because the test is about trades we can really make, and the code had counted every agreed idea. Nothing else changes; such ideas are still scored with all the others and shown as a number beside the test.
**28 Dec, 20:50 UTC: a new check on costs, and why it leaves this test alone.** From 20:50 on an opinion had to bring 1.5% more than its costs before it became an order. A reviewer ran it over the used sets: it would have stopped 239 of 393 longs and 19 of 59 shorts in jumpy
stocks, so the test would have judged another group of trades than the one fixed above. Taken back for the readers about ten minutes later, before any run of theirs (17:10 and 21:50 UTC). Only an order whose costs alone pass 3% (a very small one in Hong Kong or Sydney) is not made, and like a share
nobody lends it does not count. Everything else that is an opinion keeps the check.


## Eighth test: the readers' longs in calm stocks (24 Dec, 02:24 UTC, written before any case was built or read)

**Why.** The dress rehearsal (rehearsal.md) made us split the used trades by how much a stock moves. Against the other ideas of the same day *in equally calm stocks*, longs both readers wanted in stocks swinging under 3% a day made +0.91% each after costs (344 trades,
58% right; the three sets +2.08, +0.88 and +0.19). Longs in stocks swinging 3% or more made +0.07% (201), and in the fifth and sixth tests -0.09% (246). Found by looking, in used trades, so it proves nothing; and it got weaker from set to set.

**Cases.** All 8-K filings with something in them (items 1.01, 1.02, 2.01, 2.02, 2.05, 2.06, 3.01, 4.01, 4.02, 5.01, 5.02, 7.01, 8.01) accepted from 28 October to 16 December 2026 by US-listed companies whose stock swings under 3% a day, trades $20M+ a day and costs $5+,
at least five days away from any case of an earlier test on the same stock, one per stock per week. About 700 to 900. Two blind Opus readers, same instructions, up to 9 cases per file, filing, headlines and prices as in the fifth test.

**Main question.** Longs both want, entered at the next open and held five sessions, after costs, capped at 20%, against the average case of the same day (which is itself a calm stock with a fresh filing). **Pass:** at least 80 trades and a 90% range (days drawn at
random) above zero.

**What follows.** Pass: longs in stocks under 3% a day count as a tested kind (they no longer share the eight places for untested ones), and the readers' longs in stocks swinging 3% or more are no longer traded, only tracked: 447 such trades have made nothing.
Range below zero: the readers stop buying calm stocks. Anything else: nothing changes. Also reported, without consequences: shorts, results against other filings, rank correlation.

**Locked at 02:38 UTC, before any price was looked at.** 849 cases on 35 days (8-K only; the 6-K filings were left out because their form says nothing about their content). Both readers answered all 849 (117 files each, no reader opened anything but its file).
Decisions: `decisions_calm8_a.json` (sha256 63f8c57b...d525b4) and `decisions_calm8_b.json` (203bc1c3...6970ed74). Scoring script fixed before the readers started: `score_calm8.py.txt` (dc35a378...).

**Result: not passed, nothing changes.** All 849 cases could be scored.

| against the average case of the same day, after costs | trades | right | average | 90% range |
|---|---|---|---|---|
| **Longs both want (the question)** | 143 | 55% | **+0.60%** | -0.23 to +1.38 |
| ... on results filings | 98 | 60% | +1.01% | -0.03 to +2.00 |
| ... on other filings | 45 | 44% | -0.31% | -1.39 to +0.67 |
| Shorts both want (no consequence agreed) | 28 | 64% | +1.99% | +0.67 to +3.35 |

The +0.91% from the used trades came out at +0.60%, a third smaller, as expected of something found by looking. The longs stay in the eight places for untested kinds. **The order in which the readers put the ideas holds up again:** rank correlation +0.12 over 849 cases
(one standard error is 0.03), so they do see something; what is left of it after costs in calm stocks is small.

### All six sets of unseen or once-used cases together (4,466 cases, a look back, not a test)

| after costs, against the average idea of the day | trades | average | 90% range | by set |
|---|---|---|---|---|
| **Shorts both want** | 255 | **+2.7%** | +1.7 to +3.6 | +5.5, -0.3 (results), +2.1, +4.3, +1.7, +2.0 |
| ... in stocks swinging 4%+ a day | 136 | +2.7 to +8.1 by swing | | |
| ... in stocks swinging under 3% | 101 | +0.6% | -0.9 to +2.1 | |
| Shorts only one of them wants | 178 | +1.0% | -0.8 to +2.8 | |
| **Longs both want** | 939 | **+0.35%** | -0.3 to +0.9 | +1.8, +0.1 (results), 0.0, +0.8, -0.7, +0.6 |
| ... in stocks swinging under 3% | 491 | +1.0% | +0.5 to +1.4 | +3.4, +1.1, -0.2, +2.9 (1), +0.6 |
| ... in stocks swinging 3% or more | 448 | below zero | | |

What the readers can do is tell which ideas will do badly: the lowest tenth of a day's probabilities did 2.3% worse than the day's average, the highest tenth 0.65% better. Asking for both votes is right: one vote alone is not enough. This is why the live places are kept
for shorts in volatile stocks (up to 14, against 8 for everything else).


## Ninth test: Opus's own "watch" shorts (24 Dec, 04:27 UTC, before any of its cases exists)

**Why.** 97 of Opus's 99 calls since 28 November ended as "watch" and were not traded. Looking back at its shorts in US stocks we could really short ($5+, $20 million a day), one per stock and week, from the next open to the tenth close, against the
Nasdaq 100 times the stock's own beta, after 0.6% costs, capped at 20%: +5.4% each, 77% right. But that is 13 cases bought in two weeks, one theme (AI cloud and crypto miners) and one trade (APLD) at the cap, and after five sessions it is +0.5% on 21. It is
no evidence; it is worth a test because the test costs nothing.

**Cases.** Every short thesis by Opus that was opened with the tier "watch" (`opened_as`: a trigger that fires later changes the tier, not the case) from 24 December 2026 on, the first per stock within seven days, in US-listed stocks of $5+ that trade
$20 million+ a day. Readers' and rules' theses do not count.

**The question.** First open after the call to the tenth close, against beta times QQQ, after 0.6% costs, capped at 20% either way. Script fixed now: `score_opus_watch.py.txt` (sha256 2c216ed21f08...). **Look once, when 30 cases bought in at least six different weeks
have finished** (about the middle of February). **Pass:** the average is above zero with a t of 1.65 or more (cases bought in the same week count as one group), and still above zero without the best stock and without the best week.

**What follows.** Pass: Opus's watch shorts in such stocks are paper-traded at the smallest size, held ten sessions, inside the eight places for untested kinds. Not passed: they stay on the scoreboard only. The results after 5 and 20 sessions are shown but decide nothing.

**Corrected twice before the first case.** The first version (03:20 UTC) compared dates only: a call made in the American night entered a day late, and a Korean stock's turnover was read as dollars. The second (03:50) looked at a thesis's present tier: a short whose
"close below" trigger had fired was no longer "watch", so exactly those that had already fallen would have been left out; it also put a call made on a Friday evening into the week before its entry. An independent reviewer found both. The export now goes back
90 days, or the first cases would have been gone by February.

**Shown next to it, decides nothing (added 24 Dec, 04:39 UTC, before the first case exists).** The same measure for the shorts that Sonnet or Opus threw away in the same weeks. In the four weeks to 23 December, one case per stock over ten sessions against the
S&P 500, the shorts we picked were 68% right with a typical +3.6% (62 stocks), and the ones we had thrown away were 64% right with a typical +5.0% (153 stocks). So most of what looks like skill in our shorts may be that small wild stocks fell. If this test is passed
and the thrown-away shorts did as well, the trade may still be made, but the credit goes to the kind of stock and not to Opus, and choosing is not worth paying for.

## Tenth test: shares that already fell 10% in a week (28 Dec, rule sealed 22:53 UTC before any case was built) - not passed, and spoiled

**Why.** On used cases the shorts both readers wanted in jumpy shares that were down 10%+ in five sessions made +8.6% (22 cases), while the same kind of share, not wanted, rose. If that were real, the readers should be sent such shares every morning, not only when one files a paper.

**Test.** 450 fresh cases (354 US companies, 28 October to 18 December), headlines and prices only, two blind readers, the live instructions word for word. Asked for: at least 30 shorts both want, +3% against the day, t 2.0, +1.5% uncut with the live stop and the index as hedge, above zero in both halves.

**Result.** Both wanted a short in only 12 of 450: +0.4% against the day (t 0.1), -2.4% uncut. **Not passed, nothing built.** Even if it had worked, four such shares a day would give one short in two weeks.

**Spoiled as well.** For headlines older than a few days Google keeps only the date and stamps them 07:00 or 08:00 UTC. "Published before 12:00" therefore let headlines of the coming evening in ("Why Gogo stock skyrocketed 68.7% on Friday"); all ten readers reported it. 313 of 450 cases had headlines stamped
that way on the day itself. The buys both wanted show what it does: +5.0% with such a headline in the file (59), -0.5% without (14). None of these numbers may be used for anything.

**Do the older tests have the same hole?** Their builder is gone, so the results were asked instead. A decision taken the evening before cannot contain a headline of the entry day. Shorts both wanted, after costs, against the day:

| | decided the evening before | decided on the morning itself |
|---|---|---|
| jumpy, $20M+ a day, $5+ | +5.0% (9) | +3.0% (41) |
| cheaper or thinner, lent at 20% or less | +3.8% (21) | +3.3% (24) |

How well the readers' order fits the first day: 0.024 for evening decisions, 0.057 for morning ones (one standard error 0.022): a trace at most. In the days after the first it is 0.056 and 0.076. **The rules that are live do not rest on it.**

**From now on:** a headline without a clock time counts as published at the END of its day; one file holds cases of one day only (a later case in the same file showed what the market did after an earlier one).

## What must happen for the reasons of the trades held on 28 December (written 28 Dec, 23:27 UTC; New York closed)

**Why.** Until today the two filing readers only wrote down at which share price they would be wrong. Nine trades carried such a line, so nobody could have said later whether the *reason* had been right. From tonight they must name something other than the price; these ones get it by hand, before it happens. The price decides nothing here.

| trade | the reason, in short | right if this is seen | by | chance |
|---|---|---|---|---|
| Flowers (FLO), bought | an activist with 7.2% pushes for a new board | Hestia files a new paper or letter with demands or names, or the company announces talks or a change of its board | 20 Jan | 35% |
| Carriage (CSV), bought | an activist with 7.3% raises the odds of a sale | Engine publishes a letter or nominees, or the company says that it looks at a sale | 20 Jan | 35% |
| CVR Energy (CVI), bought | tax selling ends on 31 December | the group test below | 8 Jan | 55% |
| Ionis (IONS), bought | the same, and $374M cash | the group test below (the cash was known) | 8 Jan | 55% |
| TeraWulf (WULF), bought | the bond is placed, no more money needed; tax selling ends | the $5.25B bond is paid in full AND no sale of new or convertible shares is announced | 15 Jan | 80% |
| Almonty (ALM), bought | the Sangdong mine runs, China may tighten again | Almonty publishes tonnes or first deliveries from continuous running, or Beijing tightens its rules for tungsten | 14 Jan | 35% |
| Surgery Partners (SGRY), bought | two bidders | HealthSpan raises, or the board calls the $28 bid better | 25 Jan | 50% |
| Liberty All-Star (USA), bought | Saba goes on buying, the discount shrinks | Saba files a higher stake, or the discount to the fund's assets is at least one point smaller than on 28 December | 13 Jan | 50% |
| Perion (PERI), bought | the $11.70 offer goes through | the owners vote yes | 31 Dec | 93% |
| XMPT, bought | tax selling of city-bond funds ends | the average discount of its funds is at least one point smaller than on 28 December | 26 Jan | 65% |
| Z.AI (2513.HK), order waiting, short | frozen shares come free on 8 January | fewer than half of the frozen shares are promised to stay AND turnover in the five sessions from that day is at least 1.5 times that of the ten before | 15 Jan | 65% |
| Xunce (3317.HK), order waiting, short | the same on 30 December | the same | 6 Jan | 65% |

**The group test for "tax selling ends".** Five of the ten trades lean on it (Flowers, CVR, Ionis, TeraWulf, Almonty say so in their notes), and our own count says "leaning, not proven" (+2.6%, 8 of 11 years). So it is one bet, not five. US shares that were down 50% or more since the last close of 2025 on 24 December ($1 and more, $2M a day and more: 294 shares, the other 3,086 beside them, frozen in `year_losers_2026.json`, sha256 f559797a0718...), from the opening of 29 December to the close of 8 January, against the others. **Right if they do better by 1% or more.** If they do not, the reason was wrong for all five, also for those that went up.

**Seen while the list was made (23:33 UTC, before the window opens): for three of the five the reason does not even fit.** CVR Energy stands 1% above the end of 2025, Almonty 6%, TeraWulf is 7% down: they fell 60% from a high of this summer or autumn, but
they are no losers of the year (Ionis is, -66%, and Flowers, -52%). Counted at once, the expectation "nothing" written first: US shares 50% or more below the year's high that are down less than 25% since New Year made +0.6% against the rest from the session after
24 December to the fifth of January (8 turns of the year, t 0.3); real losers of the year +2.3% (t 1.0), most of it from 2018. So for CVR, Almonty and TeraWulf the sentence about tax selling was worth nothing from the start. The trades stay open, because they are part of the
readers' live record and nobody may pick from that by hand; the readers now get this count.

**Judged** on 26 January, all in one go.

## Reasons our own counts call worthless, in the filing readers' buys (written 28 Dec 2026, 23:47 UTC)

**Why.** Tonight's counts say that five favourite reasons to buy are worth nothing: the end of tax selling (for shares that are not down on the year), momentum, "it held its low", the 52-week low, and a new holder above 5%. The readers of finds see these counts. The readers of filings do not, on purpose: they are in a live test (80 and 160 buys) with the prompt that was tested, and a new prompt would spoil it.

**So the test itself is split, not changed.** When the readers' buys are looked at (80 closed, or 30 June 2027 if that comes first), those in which at least one of the two readers names such a reason (driver or why) are compared with the rest. The words, fixed now:

`tax[- ]?(?:loss|sell)|year[- ]end sell|momentum|relative strength|oversold|52-week low|near its low|yearly low|held (?:above )?its (?:low|gain)|based (?:at|near)|dip (?:buy|demand)|(?:new|fresh|disclosed) (?:\d+(?:\.\d+)?% )?(?:stake|13D|activist)|13D|activist`

**Guess:** the named ones do about 0.5% worse in five sessions. **What follows:** worse by 1% or more with at least 25 on each side: such reasons no longer count as a reason (both readers are asked again without them, tried on old cases first). Anything else: nothing changes. Nothing is closed or left out by hand until then.

**Seen right after the words were fixed:** of the eight buys both readers have agreed on since 24 December, seven name such a reason (all but Surgery Partners). So the rest may stay too small. If it has fewer than 25 cases, only the named ones are looked at, against zero, and nothing follows from it beyond the main plan for the readers' buys above.

**Answered on 29 December 2026, 00:10 UTC, on the old blind readings** (the plan above allowed old cases first): 897 buys both readers wanted, 216 of them with one of the words above. Named +0.61% against the day's average, the rest +0.69%, difference -0.07% (t -0.1).
So the guess was wrong and nothing follows: such reasons are neither punished nor removed, and the count planned for 80 buys or 30 June 2027 is dropped. "Tax selling" alone was -1.88% (31 cases, t -1.4).

## Headlines about jumpy shares get places in the readers' queue (from 29 Dec 2026)

Readers' prompt, rule for a trade, limits and yardstick stay as written above. Only the mix of what is read changes (`jumpy_news.md`). The look at 40 and 80 live shorts is made for all of them together, and once for headline shorts and filing shorts apart; if headline shorts are
below zero after costs at 30 closed trades, their places go back to the ordinary queue.

## What we want, in one sentence (29 December 2026, from somebody who had never seen the desk)

Each week, name five dated events at listed companies that anybody can check, public for two sessions at most, which come true 15 points more often
than an outsider expects who never saw our idea.

Why this and not "ideas that make money": thirty trades say almost nothing about skill, thirty dated promises with a stated chance do. A promise that
"nothing will change" is easy to keep, so the measure is the distance to the outsider's chance, never the share of promises kept.

## Do our readers recognise a winner? (gate test, written 29 December 2026 before any answer was in)

60 cards made afterwards from November and December: 30 shares that then moved a lot and whose clue was public the evening before, 30 look-alikes that did not.
Two blind readers with the live prompt and the live form, no web, one evening at a time. A card counts as wanted when both would trade it the same way (the live rule).
**Passed:** at least 8 of the 30 winners wanted the right way and at most 3 of the 30 look-alikes wanted. **Failed:** fewer than 4 winners the right way, whatever
the look-alikes do; then the readers are the bottleneck and get repaired before the scouts. In between: written down, nothing changed. Also reported: the average
move of everything they wanted, long and short, because a look-alike can move too.

## Stopped trials in the public register (written 29 December 2026 before any price was looked at)

ClinicalTrials.gov says when a drug trial was terminated, suspended or withdrawn, and why. The question: does the share of a listed company fall after the day on
which that entry was changed? The register keeps only the day of the LAST change, so an entry that was touched again later has the wrong day; that makes any effect
look smaller, not larger. Cases: phase 1 to 3, a company as the sponsor, last change since January 2021, the sponsor's name fits one US share, $2+ and $1M+ a day.
Short from the next opening, against 40 look-alikes, five and twenty sessions.
**Passed:** at least 60 cases, -2.5% or worse in five sessions or -5% in twenty, t of -2.5 or stronger, both halves (to 2023, since 2024) below zero.
My guess: nothing in five sessions; a little in twenty, because companies that stop trials are weak in any case. The control is the same companies' other changes
of the register (trials that go on).

### Result of the gate test, and the test that follows from it (29 December 2026, 00:44 UTC, written before the second round was started)

Failed: both readers wanted 2 of 30 winners (both the right way) and 0 of 30 look-alikes. One of the two wanted 7 times, always the right way, never a look-alike.
Their chances lay between 0.50 and 0.55 for nearly everything (middle 0.51), for winners and look-alikes alike. In the 4,095 older blind cases, read with the short prompt, both wanted 30%.

**Second round, same 60 cards, new readers, two arms with two readers each:** (S) the short prompt and short form that filings are read with; (Q) the prompt and form for
finds with the nine questions, but without the table of what we counted. Same mark: at least 8 of 30 winners wanted by both the right way, at most 3 of 30 look-alikes.
- S passes: finds are read with the short prompt as filings are; the nine questions are asked after the decision and only for the record.
- S fails and Q passes: the table leaves the readers of finds (scouts' and research prompts are not touched).
- Both pass: the one with the larger (winners the right way minus three times look-alikes).
- Neither: the form is not the reason, nothing changes, and the note says so.
Weakness known beforehand: whoever wrote the winners' cards knew which way they went, so the direction is easier to guess than in life. That is the same for all arms; it
makes the comparison fair and the level too good.

**Result of the second round (00:50 UTC).** Wanted by both readers, of 30 winners and 30 look-alikes:

| | winners, all the right way | look-alikes | single answers that wanted it (of 60 and 60) |
|---|---|---|---|
| nine questions and our table (as it ran live) | 2 | 0 | 7 / 0 |
| nine questions, no table | 7 | 0 | 16 / 5 |
| short form, as for filings | **10** | 2 | 22 / 8 |

The short form passes (8 and 3 asked). The questions without the table miss the mark by one winner, with no look-alike at all: the difference between these two is noise, the difference
to the table is not. So the mark decides, and what speaks for the short form besides is its record: 1,134 old cases wanted by both, +1.3% in five sessions against similar shares.
**Why the table did harm:** it says what a KIND of event does on average, and that is nearly always nothing. The readers took "nothing on average" as "nothing here" and the code then
asked for a special fact before it allowed a trade. But the 1,134 cases that earned something were of just these kinds. An average of nothing is no reason against one case of it.
In the test of 28 December the wish to trade had already fallen from 18 to 11 of 320 answers with the table. It stood in the output and I did not look at it.
Small faults: one reader shortened three sentences of an earlier evening after opening the next (verdicts unchanged), one saw five answers of the other after its own were final.

### Does the short form earn anything on ordinary finds? (written 29 December 2026, 00:48 UTC, before any answer; arm Q of the round above was still being read)

Short form after its round: 10 of 30 winners wanted by both, all the right way, 2 of 30 look-alikes. Passed. But winners were chosen by hindsight. So the form exactly as it will run
(`cards.read_form`, "why not" asked after the verdict) reads 290 old finds of the desk, November to 16 December 2026: the 160 of the first table test and the 130 of the second,
whose prices nobody has looked at. Two new readers, in order of time, no look-ups.
Measured: finds wanted by both, against the 40 most alike shares, five sessions from the next opening, with the live limits, the live stop (3.5 ranges, at closing prices) and costs
(`tests/timid3.py`, written before). Days resampled.
- The whole 90% range below zero: finds go back to the long form, and nothing else of today changes.
- Anything else: the short form stays, half size as now, and is judged on live trades like the readers' longs (80 and 160 trades).
- Also written down: how many are wanted (the readers of filings wanted 30%), longs and shorts apart, and the same for ten sessions.

**Result (00:55 UTC), all 290 answered twice.** Wanted by both 29 (10%), by one 12, by none 249. Seven of the 29 lie outside the live limits (price, turnover) and are not counted.

| wanted by both, after costs, against 40 alike | 5 sessions | 10 sessions |
|---|---|---|
| all | -4.1% (22; 90% range -11.8 to +3.0), 41% right | -4.2% (19; -12.3 to +5.8) |
| longs | -5.9% (12; -7.8 to -2.0), 25% right | -6.6% (11; -8.4 to -2.5) |
| shorts | -1.9% (10; -17.1 to +10.7), 60% right | -0.8% (8; -23.6 to +14.9) |
| wanted by none | -0.2% (201; -1.5 to +1.2) | -0.1% (175; -3.1 to +1.8) |

By the rule: the range includes zero, so the short form stays at half size and is judged live. That is all this shows. **It is no sign that the finds earn anything: the average is negative**, and one
short (BNAI, -64%) and one long (ABEO, -44%) make much of it. Ten percent wanted, not thirty: most old finds were bare headers of filings without a figure, and the readers said so ("unproven").
The longs look bad. They are 12, on few days (seven of them on 6 November), and were looked at apart only as a side question, so they decide nothing here.
Two of the 29 were marked as known by a reader; without them -4.4% (20).

**Written now, before any live trade read the short way:** besides 80 and 160 trades for all, the LONGS from finds are judged by themselves at 40 closed: whole 90% range below zero, and finds are no
longer bought, only sold short; anything else, no change. No size goes up before 80, whatever the average says.
Eight of the 290 (3%) carried the ticker of another company with a similar name (REI for Riley Permian, COGT for Cognition, BLZE, NXT, IMNM, APPS, ANAB, NAVI); the readers noticed each one.

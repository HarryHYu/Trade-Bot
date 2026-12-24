# Look-back at every idea, 27 Nov to 22 Dec 2026

## Short answers

**How often was the reason right?** 268 ideas could be tested. The stated reason was right in 154 (57%). In 74 of those the price had already moved, and in
31 something bigger swamped it, so only 49 were right *and* still worth trading.

**Why were the others wrong?** 51 had the wrong link between the event and the stock, 35 guessed the wrong outcome, 23 had wrong facts. (5 had no real reason at all. Another 44 are too early to call.)

**What really moved the prices?** Money moving in and out of whole sectors (96), commodities and macro (59), company news (45), the whole market (37), deals (31),
new shares being sold (27). For 67 no cause was found.

**Why did the bot pass on nearly everything?** 1,446 flags became 520 picks, 95 full research runs and 1 trade. The main reasons were faults, not judgement:
81 of the 95 verdicts came back without a probability, any single failed check meant "watch only", watch orders were triggered by the bot's own notes, and
SEC filings arrived blank. All fixed.

**Was it the API limit?** Mostly no. Running all 517 tradable ideas through every layer with no cost limit, the old rules still gave only 16 to 20 trades.

**Was passing the right call?** Usually. Of 409 ideas reviewed, stopping was right for 320, made no difference for 55 and was a mistake for 32 (2 unclear). The commonest false reason was
"already priced in" (12 of the 32), then not opening the filing (8 of the 32).

## With no cost limit, would it have made money?

Two readers looked at every idea separately, seeing only what was public at the time. We count a trade when both wanted the same one.

| Test | Ideas | Trades | Right | Against the index, after costs | Against the average idea of the same day |
|---|---|---|---|---|---|
| December ideas (the rule was chosen here, so it flatters itself) | 350 | 73 | 63% | +6.1% | +6.4% |
| Unseen ideas, 28 Oct to 26 Nov | 578 | 175 | 61% | +2.0% | +2.5% (90% range +0.1 to +4.5) |
| Unseen company results, 28 Oct to 6 Nov mostly | 720 | 294 | 58% | +1.9% | **+0.4% (range -0.9 to +1.6)** |

All figures are averages per trade over 5 sessions; the last column is before costs of 0.2 to 0.6%.

**Then a third test, with the pass mark written down first: 1,093 more unseen news ideas, 202 trades, 50% right, +0.1% after costs. It did not pass.** All three unseen
sets together: 634 trades, 53% right, **+0.5% each** against the average idea of the same day, after costs (90% range -0.1 to +1.1).

**What this says.** The +2% from the first unseen set was too good. If the readers have an edge it is small, and it is not proven. Trades stay at the smallest size,
at most 12 at a time, and the bot now scores every read by itself.

A fourth test put a different model (Sonnet) next to Opus: 110 trades, +0.5% (90% range -0.7 to +1.7). Not passed either.

**What did hold up needs no AI.** Tested on years nobody had looked at, with the pass mark written down first:

| What happens to a stock | Then, in five sessions | As a short after costs |
|---|---|---|
| Trading halted because the price moved too fast | 9 to 10% worse than similar stocks | +6.7% (2021 to Sep 2025), but +0.8% since |
| Doubles within five sessions | 10 to 12% worse | +4.5% since June 2021, where it was found; +3.3% (t 1.4) on the test years 2015 to 2021: not passed once the price table was corrected, so only watched |
| Very volatile and files to issue new shares (S-1, F-1, effective, 8-K 3.02) | 3 to 6% worse | +1.3 to +4.5% |
| Reverse split | 5 to 10% worse | nothing reliable |

More than half of the short profit comes from stocks with many undelivered shares, where borrowing was probably hard; without them the three rules made about +4.0% a year, and the two that still trade +1.7% (`portfolio.md`). All of these say "do not buy" as well. The shorts only count where the shares can be borrowed, which old prices cannot tell us, so they are small and judged on live trades. Since then two more passed: wild stocks of companies with cash for under
two quarters lag similar ones by 4% over 20 sessions (`cash.md`), and, the first reason to **buy**, insiders who pay $100,000+ after their stock has already risen 20%+ (+2.4% against similar stocks, nothing against the index, `insiders.md`). Did not hold up: other insider buying, drift after
results, IPO lock-ups, and stocks catching up with peers that already moved. See `halts.md`, `doubled.md`, `new_shares.md`, `lockups_splits.md`, `links.md`, `filings2.md`.

## What we never saw

112 stocks made very large moves in the window. 33 were whole-sector moves, 20 were results, 12 were drug trials, 8 contracts or products, 7 takeovers; 10 had no cause we
could find. Of the 37 that had a company filing on file, 33 had been described as empty because the text never loaded. Full list: `missed_movers.md`.

## What changed on the live bot

- Two independent readers look at every good new idea; both must want the same trade. Smallest size, held 5 sessions with a wide stop: the old tight stop threw
  away about 0.8% per trade.
- Results filings are read like any other idea, by how interesting they look. (They were briefly put first; the third test did not support that.)
- Filings are opened and read. Prices before and after the news, share counts and past notes are looked up by code and handed to the model.
- 11 rules from this look-back are in the prompts (`rules.md`); 10 others were thrown out because they did not hold up.
- No buying within 5 sessions of a one-day jump over 25%. No more than 3 open positions on one theme.

- A separate review of the new code found 12 faults before they could do harm: for example a second position in a stock already held, buying after a jump
  overnight, and trading on public holidays. All fixed and covered by tests.

## Read this with care

- Eight weeks of one market. Big moves in AI and crypto stocks count more than once.
- The tests assume we could buy at the next open and borrow shares to short. Small stocks are often not that easy.
- "Why it moved" was judged by reading news after the fact, and 67 causes were not found.

**A trap to remember (24 Dec).** Measured against similar stocks instead of the other ideas read that day, the readers' agreed trades look far better: +1.75% in five sessions (629 trades, t 5.0) instead of +0.5%. That is not skill. In the results set every
company beat similar stocks by 1.4% in those two weeks, also the ones the readers turned down, and over a full year results bring nothing. The most recent news set shows +0.00% on longs by either measure. The fair measure stays the average
idea of the same day.

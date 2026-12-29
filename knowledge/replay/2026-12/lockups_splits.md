# IPO lock-ups and reverse splits

Two more events with a date known in advance, no AI needed. Entry at the open, exit at the fifth close, moves against stocks of the same size and wildness capped at 60%.

**Found** (24 Dec 2026) on April 2021 to September 2025 / October 2025 to December 2026:

| | Cases | Against similar stocks | As a trade after costs |
|---|---|---|---|
| Buy at the open of the first session 180 days or more after a stock's first trade ($20M+ a day, $5+) | 117 / 72 | +2.7% (t 3.4) / +3.4% (t 2.4) | +1.6% (t 1.9) / +2.3% (t 1.5) |
| the same on day 120, 150 or 165 instead (the run-up to the lock-up) | about 110 / 75 | -0.6, +0.6, -0.6 / -1.8, -1.7, -1.6 | -2.2, -0.3, -1.6 / -3.2, -2.7, -2.3 |
| Reverse split: short at the open of the session after the first split-adjusted day ($2M+ a day, $1+) | 256 / 267 | -8.2% (t -7) / -9.7% (t -6) | +1.5% (t 1.0) / +3.5% (t 1.7) |
| Forward split, buying | 87 / 27 | nothing | |

Idea behind the first: insiders may sell for the first time after about 180 days, everyone knows it, so the stock is sold before and recovers once the day has passed. Nine entry days were looked at (from 15 sessions
before to 10 after); -1, 0, +1 and +10 were positive in both stretches, the others were mixed.

## Test, fixed before the older years were looked at for this (24 Dec 2026, 00:20 UTC)

**January 2015 to March 2021**, same definitions. "First trade" = first day of the price history.

1. **Lock-up, buy.** Costs 0.6%, SPY hedge, no stop. Passes if (a) the mean against similar stocks is above zero with t above 2, and (b) the trade after costs has a mean above zero and is positive in at least 4 of the 6 years 2015 to 2020.
2. **Reverse split as a warning** (nobody buys for 10 sessions). Passes if the mean against similar stocks is below zero with t under -2 and in at least 4 of the 6 years.
3. **Reverse split as a short.** 1% fees, borrowing at 150% a year, stop at +50%. Passes if the mean after costs is above zero with t above 2 and in at least 4 of the 6 years. Then live only where Interactive Brokers lists shares.

Known limits: companies delisted since are missing. That makes shorts look worse than they were and purchases slightly better.

## Result (24 Dec 2026)

| | Cases | Against similar stocks | As a trade | Verdict |
|---|---|---|---|---|
| 1. Lock-up, buy | 157 | +0.7% (t 0.8) | -0.4% (t -0.4) | **failed, not built** |
| 2. Reverse split, warning | 94 | -4.6% (t -2.4), 69% did worse, 4 of 6 years negative (2015 +4.5, 2019 +0.2) | | **passed: nobody buys for 10 sessions** |
| 3. Reverse split, short | 94 | | +0.6% (t 0.3), 50% won | **failed, not built** |

The lock-up trade had t 3.4 and 2.4 on the two recent stretches and is nothing on the older one. Out of nine entry days and several filters the best one always looks good.

**The price table was corrected on 24 December 2026.** It had left out splits made after the price files end, so some stocks showed a price many times too high. All numbers above are computed again; no verdict changed. The first correction went too far: it also undid 31 splits
that Yahoo never worked into its closes. That dropped 4 of the 94 cases of test 2 (TOPS three times, MBRX once, really at $1.72 to $4.70) and made it look failed (-3.3%, t -1.8). With those splits left alone it is -4.6% (94, t -2.4) as before. The pass is thin: it
hangs on those four cases. The later years say the same more clearly (-8.2% and -9.7%).

## After a blank-cheque merger: the ban ends about 180 days after the closing (28 December 2026, 16:57 UTC)

Rule first (`score_spac_bans_end.py.txt`): the American twin of the Hong Kong rule, nearly all shares frozen, a small float, the day known. Short two sessions before day 180, against the 40 most alike shares, before costs. Day = closing + 180; the contracts were not read.

| day after the closing | cases | 5 sessions | 10 sessions |
|---|---|---|---|
| 120 | 164 | -0.5% | +1.6% |
| 150 | 159 | +2.6% | +2.2% |
| **180** | 152 | **+0.5%** (t 0.4) | +2.0% (t 1.7) |
| 210 | 155 | +1.6% | +1.0% |
| 365 | 145 | +2.0% | +2.7% |

**Fails** (asked: +4% and 3 points more than on days 120 and 150). These shares sink all the time, the day adds nothing. Why Hong Kong is different is a guess: there the law itself freezes every old share to the same day without exceptions, while American contracts end early, for some holders sooner than for others, and the company
registers the shares for resale long before.

## Merged shares once more, by how jumpy they are (29 December 2026, 01:36 UTC)

Our best rule (new shares) pays only in very jumpy shares, so the same split was asked of reverse splits. Mark written first: $2+ after the merge, $5M+ a day, range over two normal days 40%+, short from the opening after the first merged day, five sessions, stop at two daily ranges, loan 150% a year, costs 1.25%; 40 cases, +4%, t 2.5, both halves and the vanished companies above zero. Guess: +4%, t 1.8, not passed.

| | cases | after costs | t | won | worst |
|---|---|---|---|---|---|
| range 40%+ | 138 | +3.0% | 1.1 | 68% | -136% |
| to 2021 / since 2022 | 29 / 109 | +4.0% / +2.7% | 0.6 / 0.9 | 62% / 70% | |
| $5+, $20M+ a day | 33 | +5.5% | 1.4 | 61% | -58% |
| range 26-40% | 35 | +0.9% | 0.2 | 57% | |
| under 26% | 126 | +0.6% | 0.6 | 40% | |

**Not passed.** Two in three fall, but single ones more than double. A merge is a sign that new shares may come; the paper for the new shares itself is what pays (+9 to +13%), and the rule already waits for that. The ban on buying after a merge stays.


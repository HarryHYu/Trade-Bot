# Is the opening a good moment to buy?
28 December 2026. Rule and guess written first.

**Why asked.** Every order of the bot goes out at the opening after the decision. ALM jumped 4% at the opening of 28 December, was bought at 9.88 and stood at 9.20 five minutes later. One case, so it was counted: all US shares since 2018 ($5+, $2M+ a day), opening to
close of the same day, against the average share of the same wildness that opened without a jump.

| jump at the opening (without the market's) | calm (under 3% a day) | 3 to 6% | wild (6%+) | wild, ten sessions from that close |
|---|---|---|---|---|
| +1 to +3% | -0.1% | 0.0% | -0.1% | -0.2% |
| +3 to +8% | -0.1% | -0.1% | -0.3% | -1.5% |
| **over +8%** | -0.3% | -0.2% | **-1.7%** (4,390, t -6.1; both halves) | **-6.6%** (t -8.8) |
| -3 to -8% | +0.1% | +0.4% | +0.3% | -2.1% |
| under -8% | +0.4% | +0.3% | -0.7% | -7.2% (t -10.7) |

- **The opening is fine.** A jump of 3 to 8%, as with ALM, costs 0.1 to 0.3% by the evening, less than the 1% asked for. Waiting for the close would earn nothing. (Guess: 0.7% in wild shares.) With fresh news the numbers are smaller still.
- **One bucket passes:** a wild share that opens more than 8% up. It loses 1.7% by the close and goes on losing, so waiting does not help either: the purchase is dropped (`no_long_after_gap_pct`). Part of the -6.6% comes from these shares being the wildest of
  their class; the 1.7% on the first day hardly.
- Dead companies are missing, so the truth for wild shares is a little worse.

Script: `score_opening.py.txt`.

## Can the fall after such a jump be sold short? (same day, 15:49 UTC)
Seen first: shares that move 12% or more on an average day, stand at $5+ and trade $20M+ a day, lose heavily in the ten sessions after opening more than 8% up. The rule was then fixed in writing (short at the next opening, ten sessions, stop 50% above the entry, against the Russell 2000, after 1.2% costs) and handed to a second program that had not seen the first.

| Borrowing fee a year | first program (547 cases) | second program (521) | to June 2022 / since |
|---|---|---|---|
| 40% | +9.2% | +7.8% (t 4.2) | +2.8 / +11.7 |
| 100% | not run | +5.8% (t 3.1) | +0.8 / +9.7 |
| 300% | not run | -1.0% | -6.1 / +3.1 |

**Failed by the marks set beforehand, narrowly.** On companies that no longer exist, which nobody had looked at, it made +1.7% a trade (71 cases since 2018) where +3% was asked.
- The jump itself adds little: equally wild shares without one +3.0%, with one 2.8 points more (t 1.3).
- Without the best 5% of the trades +2.1%; without any paper for new shares in the days before +4.3%, and zero before mid-2022. With such a paper the live new-share rule trades them already.
- The profit sits in shares that were asleep before the jump (under $2M a day: +8.6%), exactly those nobody lends cheaply; shares that always trade a lot lost 2.9%. In 30% of the cases a short could not simply have been opened that morning.

**So:** no trade. The bot stores the fee of every share every evening; on 1 March 2027 the new cases are counted with real fees.
Scripts: `score_wild_jump_short.py.txt` (first program and the rule), `score_wild_jump_short_checked.py.txt` (second).

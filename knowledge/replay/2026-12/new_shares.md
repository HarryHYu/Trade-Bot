# New shares in wild stocks: a rule that needs no AI

**Found** (24 Dec 2026) on every SEC filing of 5,125 US companies from October 2025 to December 2026, 103 filing types, entry at the first open after the filing, exit at the fifth close,
compared with the 15 stocks most alike that day (traded value, daily swing, 5- and 20-day run, opening gap) that had no such filing in the last ten sessions.

A stock that swings 6% or more a day, trades $20M+ a day at $5+, and files to issue new shares (S-1, F-1, S-3, F-3, 424B5, 424B4, POS AM, a registration
going effective, or an 8-K with item 3.02) then falls **5.8% more than its lookalikes** in five sessions: 365 cases, 67% fell more, all five quarters negative (-3.5, -6.4, -8.1, -6.2, -3.3).
In stocks that swing less than 6% there is nothing. The same stocks on other days do not fall (-0.4%).

Tested and dropped on the way: insider buying (CEO or CFO buying $50,000+ made +1.7% in October 2025 to March 2026 and +0.3% in the following nine months).

## Test on unseen years (written before the data was downloaded)

The 6% line was picked after seeing the data above, so the rule is now fixed and run on **January 2022 to September 2025**.

- Forms: S-1, S-1/A, F-1, F-1/A, S-1MEF, S-3, F-3, 424B5, 424B4, POS AM, EFFECT. (8-K items are not in the SEC's quarterly index, so 3.02 is left out.)
- 20-day average traded value $20M+, price $5+ at the time (later splits undone), 60-day average daily move 6%+, one case per stock per ten sessions.
- Only the filing date is known, so entry is the open of the session after that date; exit at the fifth close; moves capped at 60%.
- Compared with the 15 nearest stocks as above.

**Passes if** the mean is below zero with t under -2 (weeks as the unit) and at least 10 of the 15 quarters are negative. If it passes, the bot may short on it at the smallest size and
readers are told the number. If not, nothing is built.

Known limits: today's list of stocks leaves out companies that were delisted since, which makes the fall look smaller, not larger; borrowing costs are not in the numbers.

## Result (24 Dec 2026): PASSED

490 cases on the unseen years fell **3.4% more than their lookalikes** (t -3.6, 62% fell more), 11 of 15 quarters negative. The effect is smaller than the 5.8%
that prompted the test, as expected. It is not steady: from the second to the fourth quarter of 2024 it was reversed (+1.9, +0.8, +3.2).

| | Cases | Against lookalikes |
|---|---|---|
| Swing over 6% a day (the rule) | 490 | -3.4% |
| Swing 4 to 6% | 188 | -0.8% (could be chance) |
| Swing under 4% | 1,981 | 0.0% |

**As a trade** (short at the next open, stop 2 average daily ranges away, out after five sessions, 0.6% fees, borrowing at 50% a year, index hedged): +1.9% each in
2022 to 2025 (t 1.9) and +4.7% since (t 4.1). About 60% win. One in twenty loses 24 to 32% or more and the worst about 100%, because the price can jump past the stop overnight.

**Not tested on the old years:** 8-K item 3.02 (unregistered sales), which the SEC's index does not list. In the newer data it gave -5.7% on 120 cases, and the live rule includes it.
The stop and the five sessions were looked at on both periods, so treat those two choices as mildly fitted. Holding 8 to 10 sessions looked better still, and is left for later.

**Built** (`src/tradebot/newshares.py`): shorts at the smallest size, at most 8 at a time; nobody buys such a stock for 7 days; the readers are told; the simulator now charges borrowing.
Funds are left out: they issue shares every day. **How it is judged:** after 40 live trades the average must be above zero after costs, or it goes.

## Second check, fixed before the data arrived (24 Dec): 8-K item 3.02 on the old years

The live rule also acts on 8-Ks with item 3.02 (unregistered sales), which the first test could not cover. The SEC's per-company lists do carry the items and exact times, and are being
downloaded now. Same rule, January 2022 to September 2025: swing 6%+, $20M+ a day, $5+, one case per stock per ten sessions, entry at the first open after the filing was accepted,
exit at the fifth close, against the 15 nearest stocks without any new-shares filing in ten sessions. **Item 3.02 stays only if the mean is below zero with t under -2.**
Known gap: companies with more than about 1,000 filings since then are cut off at the older end.

## Third look, fixed before the data was opened: 5 or 10 sessions?

On the 2015 to 2021 cases, the same trade (stop 2 average daily ranges away, 0.6% fees, borrowing at 50% a year, index hedged) held for 5 and for 10 sessions. The live rule changes to 10 only if the
10-session mean is at least 1 point higher **and** its t is at least as high.


## Results of the second check and the third look (24 Dec)

**8-K item 3.02, January 2022 to September 2025: passed, stays.** 215 cases, -4.8% against lookalikes, t -3.3, 68% fell more. Where no other new-shares form was filed: 168 cases, -4.5% (t -2.7).

**All forms, January 2015 to December 2021: weak.** 653 cases, **-0.7%** (t -0.9), 12 of 27 quarters negative. By the rule written beforehand it stays, because the mean is below zero, but that is not
support: as a trade (stop, fees, borrowing at 50%) it **lost 2.2% each** in those years. Holding 10 sessions was no better there (-2.3%), so five stays.

The forms are very different, and the ranking is similar in all three periods:

| Against lookalikes | 2015 to 2021 | 2022 to Sep 2025 | since Oct 2025 |
|---|---|---|---|
| S-1, F-1 and amendments | -4.3% (95) | -4.2% (126) | -8.5% (55) |
| Registration effective | -3.2% (199) | -4.7% (182) | -5.8% (79) |
| 8-K item 3.02 | not available | -4.8% (215) | -5.4% (128) |
| 424B5, 424B4 | -1.1% (455) | -5.1, -9.0% (271) | -4.0% (155) |
| S-3, F-3 | +0.3% (111) | -1.3% (88) | -6.4% (42) |
| POS AM | +3.8% (32) | +0.2% (36) | -8.7% (13) |

**Change on the live bot:** it now shorts only on the first three lines (221, 410 and 222 cases: -3.1%, -3.9%, -6.3%; t -3.1, -3.3, -4.6). A 424B only stops the desk from buying. S-3 and POS AM are ignored.
**This cut was made after seeing the table**, so the numbers flatter it. As a trade: +1.6% (t 1.2), +1.7% (t 1.4) and +4.5% (t 2.6). With borrowing at 150% a year nothing was left before October 2025, so
it trades only when the listed fee is 100% or less. What the rule skips for lack of shares is still tracked on paper.

## Only the really wild ones? (24 Dec, 01:58 UTC, written before 2015 to 2021 was split this way)

**Where it came from.** A dress rehearsal ran the live trading code through past months with a moved clock. One short (REPL, July 2026) lost 2.5% of the account overnight. Its position was large because its
last 14 sessions had been fairly calm. Splitting all 627 shorts since June 2021 by the average daily range of the 14 sessions before the entry, as a share of the price (after 0.6% fees and borrowing at 50% a year):

| Average daily range | 2021 to Sep 2025 | since Oct 2025 |
|---|---|---|
| under 10% | -1.9% (100) | -0.3% (64) |
| 10 to 15% | -0.9% (106) | +0.8% (82) |
| 15 to 20% | +1.1% (72) | +6.7% (26) |
| over 20% | +6.6% (128) | +15.6% (49) |

All of the profit is in the third with the widest range, and because the size is set by the range, the other two thirds get the larger positions.

**Test on 2015 to May 2021** (the 221 shorts of the narrower rule, same costs, stop at 2 average ranges, five sessions). **Pass:** the shorts with an average range of 15% or more made at least +2% each, and at least
3 points more than the rest. **What follows.** Pass: only stocks with an average range of 15% or more are shorted after such a filing; the rest are still banned from buying and tracked. Not passed: nothing is
shorted differently, but no position may be larger than 1.5% of the account.

**Result (24 Dec): not passed.** With the index hedge the 95 shorts with an average range of 15%+ made +1.9% each, the other 126 +1.3%; without it +1.1% and +1.0%. The steep slope since 2021 was not there before.
Nothing is shorted differently. The position limit of 1.5% of the account is in (`max_position_pct` under `new_shares: exits`): over the 627 shorts since 2021, at the live size, it moves the total
from +9.7% to +13.1% of the account and the worst single loss from -2.1% to -1.7%, so it costs nothing.

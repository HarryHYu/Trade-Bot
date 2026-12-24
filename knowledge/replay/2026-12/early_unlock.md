# Lock-ups that end early because the price stayed high: is the day a good short?

24 December 2026, because of Agility Robotics (AGLT). After a SPAC merger insiders may often sell early once the price was at $12 or more on 15 or 20 days. We knew one case, Infleqtion, down 23% in ten sessions. One agent collected the others; the rule was
written before any price after the day was looked at. Main figures checked against the raw results; the clauses were read by the agent alone.

**Answer: no.** Short at the close of the day the condition is met, against small companies (IWM), 11 clean cases (15 were wanted):

| | Mean | Median | Fell | Worst for the short | Without the best two |
|---|---|---|---|---|---|
| 5 sessions | -2.1% (t -0.5) | -6.9% | 64% | +23% | +1.9% |
| 10 sessions | -6.3% (t -0.8) | -3.8% | 55% | +38% | +1.9% |

Asked for were a mean under -3%, a median under 0, 60% falling and still below zero without the best two. On ordinary days the same stocks lost 1.4% in 5 sessions and 3.3% in 10, so the day itself adds little. On the way the price rose 16% against the short on average, 51% at worst.

**Seen on the way, not proven:** selling one session EARLIER did better: -5.2% after one session (9 of 11 fell, t -3.1), -6.5% after five, -8.7% after ten (still -3.7% without the best two). It is the best of three entry days on 11 cases, so it needs new cases. Agility is the first one (`inbox/20270107-2000-rejected.json`).

**Weak points.** 149 of 494 companies have no usable price any more, mostly failed ones, so falls are probably understated. In five of the 11 only the founders' shares came free. Four clauses were not read (SMX, AEON, FLYX, XRPN).

## The cases
`b10`: the ten sessions before; then sessions after, raw / against IWM; `high10`: highest price within ten sessions.
```
PLBY  2021-03-18 other 2021-03-19 (1) minmargin 0.3% normal end 2021-08-10 px 17.05 $6M/d | b10 46.7/41.1 | 1:+7.3/+6.6 3:+7.3/+11.0 5:+0.8/+4.6 10:+37.1/+37.8 20:+125.2/+125.5 | high10 +50.9
BFLY  2021-03-15 other 2021-03-15 (0) minmargin 33.7% normal end 2021-08-11 px 18.32 $86M/d | b10 -5.1/-8.8 | 1:-7.4/-5.7 3:-2.2/+1.7 5:+7.3/+11.2 10:-1.2/+7.3 20:-10.7/-5.0 | high10 +10.3
PCT   2021-04-15 other 2021-04-15 (0) minmargin 89.0% normal end 2021-09-17 px 28.15 $32M/d | b10 10.4/8.9 | 1:-7.7/-7.9 3:-17.8/-14.6 5:-8.1/-6.9 10:-5.7/-7.4 20:-61.6/-57.8 | high10 +2.5
NRXP  2021-06-22 other 2021-06-22 (0) minmargin 10.8% normal end 2021-11-24 px 13.30 $4M/d | b10 -22.3/-20.2 | 1:+0.4/+0.0 3:+5.6/+3.7 5:-10.2/-10.9 10:-21.4/-19.5 20:-24.0/-21.4 | high10 +6.9
HGTY  2021-12-31 other 2021-12-31 (0) minmargin 11.7% normal end 2022-12-02 px 14.18 $8M/d | b10 -15.1/-19.4 | 1:+1.9/+0.6 3:+18.0/+20.3 5:+17.8/+20.6 10:+5.8/+9.4 20:+0.6/+10.1 | high10 +31.9
NRGV  2022-04-11 other 2022-04-05 (-4) minmargin 1.8% normal end 2025-02-10 px 14.78 $15M/d | b10 -1.5/3.2 | 1:-7.3/-7.6 3:-12.9/-14.2 5:-12.0/-14.6 10:-2.1/+2.4 20:-28.7/-17.7 | high10 +3.5
PGY   2022-08-22 other 2022-08-22 (0) minmargin 30.3% normal end 2022-12-22 px 16.67 $161M/d | b10 -20.4/-19.3 | 1:-6.1/-6.2 3:-17.6/-20.1 5:-25.4/-23.6 10:-42.5/-36.0 20:-86.3/-79.7 | high10 +1.4
SDA   2023-06-26 other 2023-06-23 (-1) minmargin 2.4% normal end 2023-11-17 px 25.36 $39M/d | b10 85.1/87.4 | 1:-2.6/-4.0 3:+2.6/-0.5 5:-5.1/-8.9 10:-44.8/-49.8 20:-40.9/-48.7 | high10 +11.7
OKLO  2024-11-12 other 2024-11-12 (0) minmargin 31.1% normal end 2025-05-09 px 22.59 $594M/d | b10 -9.1/-16.1 | 1:+2.2/+3.2 3:-20.3/-16.5 5:-3.5/-0.6 10:-2.4/-3.8 20:-14.7/-14.8 | high10 +17.1
INFQ  2026-04-20 other 2026-04-17 (-1) minmargin 1.3% normal end 2026-08-12 px 16.00 $105M/d | b10 53.1/43.2 | 1:-6.2/-5.2 3:-12.7/-12.1 5:-16.9/-16.8 10:-23.3/-23.4 20:-28.9/-28.4 | high10 -0.7
BRUN  2026-06-08 other 2026-06-08 (0) minmargin 53.5% normal end 2026-11-08 px 29.63 $73M/d | b10 23.4/23.7 | 1:-1.6/-1.9 3:+2.1/-0.2 5:+26.4/+22.7 10:+17.8/+13.8 20:+0.7/-2.6 | high10 +36.6
```

## The rule, as written beforehand
Condition day T0: the first trading day on which the count is complete, i.e. the N-th day (N as in the clause, 15 / 20)
on which the price is at or above the level (usually $12.00) within the clause's window (usually any 30 consecutive
trading days), counted from the first trading day AFTER the closing of the merger.
 - Stand-in for VWAP: the clause says "volume weighted average price" -> (high+low+close)/3; clause says "closing/last sale price" -> close.
 - Certainty: "firm" if both close and (H+L+C)/3 give the same day; "+-k" if they differ by k days; "weak" if >3 days apart or the minimum price on counted days is within 1% of the level.
 - The holders may sell from T0+1 (or T0 itself if the wording says "on the date on which").

Group A (main): early release works from closing on, without a waiting time, for at least a noticeable block (sponsor/founders or old shareholders of the target).
Group B (separate): clause counts only from day 150 (or 90 etc.) after closing: T0 = first day possible.
Left out: condition met fewer than 20 calendar days before the normal end of the lock-up; no early release; condition never met.
 If the clause frees different tranches at different prices, each FIRST trigger is the case (one case per company); later tranches noted only.

Finding cases: list of SPAC mergers that I can recall plus SEC full-text search for the clause ("equals or exceeds $12.00" "lock-up" "20 trading days within any 30-trading day period"),
screen: daily prices after closing >= level on N days out of 30. Every company that passes the screen goes in once its clause is read; none is taken out because of its outcome.
Unreadable clauses are listed as such.

Measure: base price = close of T0.
 before: close T0-10 -> close T0. after: close T0 -> close T0+1, +3, +5, +10, +20.
 raw, and minus IWM over the same days. Mean, median, share that fell, worst case for a short seller (largest rise at each horizon),
 and the largest rise against a short within 10 sessions (highest HIGH of T0+1..T0+10 / close T0 - 1).
 Second reading fixed in advance: same with entry at the close BEFORE T0 (T0-1) and at T0+1 (in case the market takes notice later) are only side figures.
 The decision is by the main figure: group A, short at close T0, IWM-adjusted, 5 and 10 sessions. t-value reported; for "worth it" I want
 mean < -3%, median < 0, at least 60% fell and still negative when the best two cases are removed.
 A comparison: same stocks, all other days from the 21st to 120th session after closing (average 5/10-day IWM-adjusted return), as de-SPACs drift down anyway.
Also: freed shares/float, Form 4 / 144 sales within 14 days.

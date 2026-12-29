# Do the readers' ideas need longer than five sessions? (24 Dec 2026)

**What was seen (exploratory).** All five unseen sets together, trades both readers wanted, against the average case of the same day, before costs, capped at 40%:

| Sessions held | Shorts | Longs |
|---|---|---|
| 5 (live today) | +2.2% (144) | +0.6% (798) |
| 10 | +3.2% (129) | +1.3% (712) |
| 20 | +5.4% (91) | +1.6% (594) |

From the close of session 5 to the close of session 20, against the five cases of the same day most alike in swing and size, one entry per stock and fortnight: shorts +4.1% (89, t 2.8 by week, 2.6 by stock), longs +0.7% (542, t 1.9 and 1.5). To session 10: shorts +1.3% (124), longs +0.8% (650, t 3.1 and 2.5).

**Why this is not enough.** It is one stretch of eight weeks, 20-session windows overlap almost completely, and the table was looked at before any rule was written.

## Test 8a (written before looking): the cases the readers did not both want to trade

Their answers are locked since the first five tests, and what these stocks did after session 5 has not been looked at. Cases: all in the five sets where the two did not both want the same trade, with a 20th session on or before 22 December. Score: average of the two probabilities, signed by
direction. Measure: slope of the return from the close of session 5 to the close of session 20 (minus the day's average of the set, capped at 40%) on the score's rank within the day (from -0.5 to +0.5), so it reads as "best minus worst of the day". Errors clustered by week and by stock, the larger of the two counts.
**Pass: above zero with t of 1.65 or more.** Also shown, without consequences: sessions 1 to 5, 6 to 10, 1 to 20, and each set.

### Result of 8a (24 Dec, `score_holding.py.txt`): passed, just

1,507 cases, 1,209 stocks. Best minus worst of the day, sessions 6 to 20: **+2.2%, t 1.71**. Sessions 1 to 5: +1.3% (t 1.1), 1 to 20: +3.3% (t 1.7). By set: +4.5, +0.1, +0.4, +7.1, +0.5%. All five are above zero, but two carry the result, and there are only five separate weeks behind it, for which 1.71 is
a softer bar than it sounds (with so few weeks 2.1 would be the proper one). A hint, not proof.

## Test 8b was dropped before anything was built

New reads of cases from the same eight weeks would give about 30 shorts and 120 longs: too few to decide anything, and they could not say whether this autumn was special. Better evidence is on its way by itself:

## Test 8c (fixed 24 Dec, cannot be known before January)

The 1,332 cases of the five sets whose 20th session is still to come (entry 25 November to 17 December): 206 longs and 53 shorts both readers wanted, 1,073 others. They are listed with their locked scores in `holding_test_cases.json`. Measured from the close of 23 December, or of session 5 if that is later, to the close of
session 20, minus the average of the same set and entry day, capped at 40%. Scored on or after 20 January 2027.

**Main question:** best minus worst of the day over all 1,332, as in 8a. **Pass: above zero with t of 1.65 or more, and both the longs and the shorts the readers wanted above zero on average.**

**What follows.** 8c passes: the readers' trades are held 10 sessions instead of 5 (not 20: that would tie up the slots four times as long on the evidence of one autumn). Otherwise 5 stays, and the live scoreboard also records 10 and 20 sessions so that the question answers itself by spring.

## Seen on 29 December, for test 8c to answer (the same eight weeks, so no proof of anything)

Why this matters: the things our ideas wait for come late. In the 257 old cases with a stated day the middle one is 38 days off, and we sell after five sessions.

All blind sets together, against 40 look-alike shares, cases with a 20th session only:

| the holding time both readers named (middle of the two) | trades both wanted | 5 sessions | 10 | 20 |
|---|---|---|---|---|
| 6 to 9 sessions | 439 | +1.1% | +2.1% | +2.9% |
| 10 or more | 387 | +1.7% | +2.7% | +3.2% |

Ideas for which they named only five sessions were worth nothing at any length, even when both agreed on the direction (1,169 cases, 0.0% after five sessions, +0.4% after twenty); with ten or more
sessions the mere agreement on the direction was worth +1.0, +1.4 and +2.1% (840, 787, 643). And of the 257 cases with a stated day, those whose event was due within a week did best (+7.2% in five
sessions, only 10 cases); later than three weeks: +0.3% (131).

**Added to 8c, fixed today:** if 8c passes, ten sessions become the rule for the readers and for the finds alike, and an idea for which both name under six sessions gets half the size only if its
trades in the new cases are again below the others. Nothing changes before 20 January.

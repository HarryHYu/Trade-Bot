# A mistake in the price table, found and corrected on 24 December 2026

**What was wrong.** Yahoo gives past prices adjusted for every split up to today. The tests need the price a stock really had on the day, for filters such as "$5 or more". The tables for 2015 to 2021 and 2021 to 2025 undid only the splits up to their own last day (28 January 2022 and 24 December 2025), not the later ones. A stock that merged its shares afterwards showed a price many times too high: CHSN on 2 December 2024 stood at $73,300 instead of $7.33, MKDW on 8 April 2025 at $12.15 instead of $0.41.

**Why it matters.** Companies merge their shares after their price has collapsed. So a penny stock passed "$5 or more" exactly because it was going to fall. That is looking ahead, and it flatters short rules with a price filter. Long rules can go either way: the insiders' rule lost purchases that did worse than the rest, so there the mistake flattered a long rule (`insiders.md`).

| | Stocks with a wrong price | Stock-days wrongly at $5+ | Stock-days wrongly at $1+ |
|---|---|---|---|
| 2015 to 2021 | 927 of 4,375 | 7.3% | 2.8% |
| 2021 to 2025 | 549 of 5,288 | 5.1% | 2.3% |
| December 2024 to December 2026 | 5 of 5,735 | 0 | 0 |

Returns were right for all but the few stocks in the second part below. What was wrong was the price filter, and with it who stood in the comparison groups. The live bot was never affected: it looks at today's price.

**How it was found.** Two agents wrote the same test without seeing each other. Their results differed by 0.37 points, and one had noticed the wrong prices.

**The correction** (`scripts/price_table_fix.py.txt`) joins the splits from all three price files and undoes every later one. Checked against known closes: TSLA 2,213.40 on 28 August 2020 (the old table said 737.80) and 891.29 on 24 August 2022, NVDA 1,208.88 on 7 June 2024, GME 347.51 on 27 January 2021, AAPL 499.23 on 28 August 2020. Where two tables cover the same days they now agree on every stock; before, 10% and 17.5% of the prices differed by more than 2%.

## Second part, the same day: Yahoo's splits are not always worked in

Three of the agents who computed the studies again found that the corrected table was still wrong for some stocks. Yahoo lists a split, but its closes do not always follow the list:

- **Not worked in before 2 January 2026** (20 stocks, among them NFE, SKIN, IMMP, MTNB): the closes jump by the size of the split on that day. NFE seemed to rise 49 times in a session. The first correction divided such prices twice.
- **Not worked in before the day of the split** (18, for example CAN, SPWR, EMBJ), or **worked in twice** (21, for example SPRB, ENVB), or **not listed at all** (26, for example LICN, WBX).
- One wrong day around a split (16 stocks).
- **Listed, but it never happened** (six: JTAI, WHLR, QTI, AMTX, PBM, MGN).

`scripts/price_table_final.py.txt` checks every split against the closes and the volume (a split moves the volume the other way, a real rise brings more of it), joins the series and only then undoes the later splits. Doubtful cases were looked at by hand;
two real falls that look like splits (SMX, CMCT) stay in. All the known closes above still match, and where two tables cover the same days no price differs any more (1.3 and 1.2 million prices).

**The best check came last:** directors and officers report to the SEC what they paid or got. For 20 stocks whose price this second part changed there are such reports. In 18 of them the final table fits: 428 of 461 reported prices lie near it, 376 within a tenth; near the first correction lay 4. The other two are AMTD (another company's ticker until 2020) and NCT (a single report; the prices around that day are sound).
The same check found three of the six splits that never happened (WHLR, QTI, AMTX). For 46 of the 96 stocks touched here there is no report, so a few of them may still be wrong. Each is one stock among 4,375 to 5,735.

**What it changed.** Every script ran again on this table. No rule the bot trades changes sides between the first and the second correction. Two thin warnings do, both back to passed: foreign company news (6-K), which the bot does not use (t -2.46, then -2.58; the mark is -2.5), and reverse splits in 2015 to March 2021 (t -1.8, then -2.4). The largest changes:

| | First table | First correction | Final table |
|---|---|---|---|
| Halts, any, against similar stocks (2021 to Sep 2025) | -10.7% (473, t -8.4) | -9.7% (432, t -7.2) | -10.0% (439, t -7.5) |
| Halted and up, as a short | +7.2% (351, t 4.2) | +6.6% (317, t 3.7) | +6.7% (324, t 3.8) |
| Doubled, as a short, 2015 to May 2021 | +4.9% (325, t 2.5) | +3.0% (251, t 1.3) | +3.3% (254, t 1.4) |
| New shares, 2022 to Sep 2025 | -3.4% (490, t -3.6) | -3.1% (403, t -3.2) | -3.1% (402, t -3.1) |
| Under two quarters of cash, 2022 to 2025 | -4.0% (t -8.6) | -3.9% (3,912, t -8.6) | -3.8% (3,962, t -8.7) |

After that 79 halt lists that had been saved empty were filled in (`halts.md`): halts -9.6% (461, t -7.6), halted and up as a short +6.1% (340, t 3.5).

The notes on halts, doubled stocks, the portfolio, filings, reverse splits and insiders carry the final numbers. Those on new shares, cash, time of day, year end, links and results carry the first correction, and so do the details below the table in `bank_tests.md`; the final table moves them by about half a point at most and changes no verdict.

**For next time.** Any table of old prices has to pass four checks before a study uses it: known closes, the same stock in two tables, one-day jumps of more than five times looked at one by one, and what insiders reported to the SEC (`scripts/price_table_check.py.txt`).

# A mistake in the price table, found and corrected on 24 December 2026

**What was wrong.** Yahoo gives past prices adjusted for every split up to today. The tests need the price a stock really had on the day, for filters such as "$5 or more". The tables for 2015 to 2021 and 2021 to 2025 undid only the splits up to their own last day (28 January 2022 and 24 December 2025), not the later ones. A stock that merged its shares afterwards showed a price many times too high: CHSN on 2 December 2024 stood at $73,300 instead of $7.33, MKDW on 8 April 2025 at $12.15 instead of $0.02.

**Why it matters.** Companies merge their shares after their price has collapsed. So a penny stock passed "$5 or more" exactly because it was going to fall. That is looking ahead, and it flatters every short rule with a price filter and hurts every long one.

| | Stocks with a wrong price | Stock-days wrongly at $5+ | Stock-days wrongly at $1+ |
|---|---|---|---|
| 2015 to 2021 | 927 of 4,375 | 7.3% | 2.8% |
| 2021 to 2025 | 549 of 5,288 | 5.1% | 2.3% |
| December 2024 to December 2026 | 5 of 5,735 | 0 | 0 |

Returns, turnover and swing were right. Only the price filter was wrong, and with it who stood in the comparison groups. The live bot was never affected: it looks at today's price.

**How it was found.** Two agents wrote the same test without seeing each other. Their results differed by 0.37 points, and one had noticed the wrong prices.

**The correction** (`scripts/price_table_fix.py.txt`) joins the splits from all three price files and undoes every later one. Checked against known closes: TSLA 2,213.40 on 28 August 2020 (the old table said 737.80) and 891.29 on 24 August 2022, NVDA 1,208.88 on 7 June 2024, GME 347.51 on 27 January 2021, AAPL 499.23 on 28 August 2020. Where two tables cover the same days they now agree on every stock; before, 10% and 17.5% of the prices differed by more than 2%.

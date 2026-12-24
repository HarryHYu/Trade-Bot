# Seven more filing types: rule written before the old years were opened (24 Dec 2026)

**Where they come from.** Every SEC form and 8-K item, October 2025 to December 2026, entry at the first open after the filing was accepted, five sessions. More than 50 kinds were looked at, so some of these are luck.

**Stricter yardstick.** Very volatile stocks fall after almost any filing. So each case is now compared with stocks of the same day in the same tenth of volatility, the same third of the last five days' move and the same half of
dollar volume (the stock itself left out). Returns are capped at 60%.

| | Oct 2025 to Dec 2026 | Cases | t |
|---|---|---|---|
| 1. 8-K item 1.01 (material agreement), stock trades $20M+ a day and costs $5+ | -0.69% | 2,711 | -5.1 |
| 2. Schedule 13D (new holder above 5%), same size | -3.36% | 153 | -5.1 |
| 3. 8-K item 3.01 (listing rule broken), any tradable stock | -4.01% | 162 | -3.6 |
| 4. 6-K (foreign company news), stock moves 5%+ a day | -2.22% | 1,451 | -6.4 |
| 5. 424B3 (resale prospectus), 5%+ a day | -3.01% | 430 | -3.2 |
| 6. PRE 14A (meeting papers, first draft), 5%+ a day | -2.74% | 195 | -2.8 |
| 7. Form D (private share sale), $20M+ and $5+ | -3.19% | 89 | -2.4 |

**Test.** The same, January 2022 to 26 September 2025. None of these forms has been looked at in those years. One case per stock and form in ten sessions.

**Pass (as a warning: do not buy):** t of -2.5 or lower, and below zero in at least three of the four years. Seven tries at that mark give a false pass about one time in 25.

**Pass (as a short), only 1 and 2,** because those stocks can nearly always be borrowed: after 0.3% costs, 10% a year for borrowing and an equal long in the S&P 500 fund, the mean is above zero with t of 2 or more. No stop, five sessions.

Delisted companies are missing, which makes shorts look worse than they were, not better.

## Result (24 Dec 2026): four warnings passed, three did not, no new short

January 2022 to 26 September 2025, same yardstick. The price table was corrected on 24 December 2026 (it had left out share mergers that came after the end of the price file, so stocks that fell later looked dearer than they were) and all seven were counted again.
The marks are the ones above, and all seven come out as before. Number 4 is on the edge: t -2.58 here, but -2.46 (2,211 cases, a miss) with the first correction, which had also undone about 30 splits that Yahoo never worked into its closes:

| | Mean | Cases | t | 2022 | 2023 | 2024 | 2025 | |
|---|---|---|---|---|---|---|---|---|
| 1. 8-K 1.01, large | -0.32% | 5,607 | -3.5 | -0.2 | -0.3 | -0.2 | -0.6 | **passed** as a warning, but tiny |
| 2. Schedule 13D, large | -0.54% | 325 | -1.0 | -0.9 | -0.3 | +0.2 | -1.1 | failed |
| 3. 8-K 3.01, any | -2.45% | 343 | -3.5 | -0.5 | -2.6 | -4.5 | -1.0 | **passed** |
| 4. 6-K, volatile | -0.96% | 2,243 | -2.58 | -0.1 | -0.9 | -1.8 | -1.4 | **passed**, by a hair, and small |
| 5. 424B3, volatile | -2.51% | 893 | -4.6 | -2.1 | -4.0 | -1.0 | -3.4 | **passed** |
| 6. PRE 14A, volatile | +0.35% | 317 | 0.4 | -1.0 | +3.7 | +0.4 | -0.7 | failed |
| 7. Form D, large | -2.67% | 125 | -2.3 | -5.5 | -0.3 | -0.1 | -3.8 | failed |

As shorts after costs: 1 lost 0.03% (t -0.2), 2 made +0.20% (t 0.3). Both failed.

**The lesson is number 2.** In the 15 months it was found in, shorting after a 13D made 3.3% a trade with a t of 4.4. In the four years before, next to nothing.

**Built** (`newshares.py`): nobody buys for a week after a listing notice (8-K 3.01, any stock) or a resale prospectus (424B3, stocks that swing 5%+ a day). 1 and 4 are too small to block a trade and are not used.

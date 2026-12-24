# Seven more filing types: rule written before the old years were opened (24 Dec 2026)

**Where they come from.** Every SEC form and 8-K item, October 2025 to December 2026, entry at the first open after the filing was accepted, five sessions. More than 50 kinds were looked at, so some of these are luck.

**Stricter yardstick.** Very volatile stocks fall after almost any filing. So each case is now compared with stocks of the same day in the same tenth of volatility, the same third of the last five days' move and the same half of
dollar volume (the stock itself left out). Returns are capped at 60%.

| | Oct 2025 to Dec 2026 | Cases | t |
|---|---|---|---|
| 1. 8-K item 1.01 (material agreement), stock trades $20M+ a day and costs $5+ | -0.68% | 2,717 | -5.1 |
| 2. Schedule 13D (new holder above 5%), same size | -3.39% | 153 | -5.1 |
| 3. 8-K item 3.01 (listing rule broken), any tradable stock | -4.04% | 161 | -3.6 |
| 4. 6-K (foreign company news), stock moves 5%+ a day | -2.19% | 1,445 | -6.3 |
| 5. 424B3 (resale prospectus), 5%+ a day | -3.07% | 430 | -3.2 |
| 6. PRE 14A (meeting papers, first draft), 5%+ a day | -2.73% | 194 | -2.8 |
| 7. Form D (private share sale), $20M+ and $5+ | -3.18% | 89 | -2.3 |

**Test.** The same, January 2022 to 26 September 2025. None of these forms has been looked at in those years. One case per stock and form in ten sessions.

**Pass (as a warning: do not buy):** t of -2.5 or lower, and below zero in at least three of the four years. Seven tries at that mark give a false pass about one time in 25.

**Pass (as a short), only 1 and 2,** because those stocks can nearly always be borrowed: after 0.3% costs, 10% a year for borrowing and an equal long in the S&P 500 fund, the mean is above zero with t of 2 or more. No stop, five sessions.

Delisted companies are missing, which makes shorts look worse than they were, not better.

## Result (24 Dec 2026): four warnings passed, three did not, no new short

January 2022 to 26 September 2025, same yardstick:

| | Mean | Cases | t | 2022 | 2023 | 2024 | 2025 | |
|---|---|---|---|---|---|---|---|---|
| 1. 8-K 1.01, large | -0.41% | 5,677 | -4.3 | -0.2 | -0.3 | -0.2 | -0.9 | **passed** as a warning, but tiny |
| 2. Schedule 13D, large | -0.69% | 331 | -1.2 | -0.9 | -0.3 | +0.2 | -1.6 | failed |
| 3. 8-K 3.01, any | -2.58% | 405 | -3.5 | -0.5 | -2.2 | -4.0 | -2.7 | **passed** |
| 4. 6-K, volatile | -0.94% | 2,400 | -2.6 | -0.1 | -1.3 | -1.7 | -1.1 | **passed**, small |
| 5. 424B3, volatile | -2.52% | 948 | -4.7 | -2.5 | -3.3 | -1.2 | -3.3 | **passed** |
| 6. PRE 14A, volatile | -0.03% | 357 | 0.0 | -1.6 | +2.7 | +0.4 | -0.9 | failed |
| 7. Form D, large | -2.52% | 142 | -1.9 | -6.5 | -1.1 | -1.0 | -1.4 | failed |

As shorts after costs: 1 made +0.06% (t 0.4), 2 made +0.30% (t 0.4). Both failed.

**The lesson is number 2.** In the 15 months it was found in, shorting after a 13D made 3.3% a trade with a t of 4.4. In the four years before, next to nothing.

**Built** (`newshares.py`): nobody buys for a week after a listing notice (8-K 3.01, any stock) or a resale prospectus (424B3, stocks that swing 5%+ a day). 1 and 4 are too small to block a trade and are not used.

# Trading halts as a signal

Source: Nasdaq's public halt feed (all US exchanges, history by date, free). LUDP is the automatic five-minute pause when a price moves too fast; T1 to T3 are halts for news.

**Found** (24 Dec 2026) on 158 trading days, about May to December 2026 (the download was half done), entry at the next open, five sessions, against stocks of the same size and wildness, stocks trading $20M+ a day at $5+:

| | Cases | Against similar stocks |
|---|---|---|
| any volatility halt that day | 121 | -8.2% (t -3.1), 35% did better |
| day up 10 to 50% | 45 | -12.5% (t -3.9) |
| day up 50%+ | 65 | -15.8% (t -4.1) |
| day down 10 to 50% | 33 | -9.8% (t -1.9) |
| halt for news | 73 | +2.2% (t 1.3): nothing |

## Test, fixed before the older days arrived (24 Dec, 00:05 UTC)

**June 2021 to September 2025.** A stock with at least one LUDP halt on a day; average $20M+ traded a day over the 20 sessions up to that day, $5+ at its close; one case per stock per ten sessions; entry at the next open; fifth close.

1. **As a warning (no buying for five sessions):** passes if the mean against similar stocks is below zero with t under -2, and negative in at least 4 of the 5 calendar years.
2. **As a short:** only for days that ended up. Nothing capped, 1% fees, borrowing at 150% a year (50% if the stock already traded $20M+ a day six sessions before), stop at +50%, SPY hedge. Passes if the mean is above zero
   with t above 2 and at least 4 of the 5 years are positive. Then it goes live only for stocks Interactive Brokers lists as available to borrow, at the smallest size.

## Result (24 Dec 2026): both parts passed

June 2021 to September 2025, 1,087 of 1,087 days downloaded; 67 of them had to be fetched again (below).

The price table was corrected on 24 December 2026. Stocks that merged their shares after the price file ended had stood in it many times too high: some 40 of the first 473 cases were really under $5. All numbers from here on are the
corrected ones. Before, the warning read -10.7% (473, t -8.4) and the short +7.2% (351, t 4.2). Both still pass, a little weaker. The table at the top did not change.

**Empty lists (24 December, later).** A reviewer who computed the test again from the rules alone found 79 of the 1,398 saved days empty, 67 of them in the test: the exchange had answered with a list without a single halt, and gives the real one when asked
again. They are filled in now. Before, the warning read -10.0% (439, t -7.5) and the short +6.7% (324, t 3.8). The bot had the same weak spot: it took an empty list as "no halts today" and never asked again. Now it does (`scan.halts`).

| | Cases | Mean | 2021 | 2022 | 2023 | 2024 | 2025 |
|---|---|---|---|---|---|---|---|
| **1. Warning:** any LUDP halt, against similar stocks | 461 | **-9.6%** (t -7.6), 67% did worse | -5.7 | -7.8 | -12.1 | -12.0 | -9.4 |
| **2. Short:** halted and up that day, after costs | 340 | **+6.1%** (t 3.5), 65% won, worst -66% | +4.6 | +5.5 | +5.8 | +7.9 | +5.7 |

Doubts looked at afterwards:

- **It paid almost nothing lately.** The same short on October 2025 to December 2026, the stretch the idea came from: **+0.8% a trade (183 cases, t 0.3)**, although these stocks still did 10% worse than similar ones. More of them were
  squeezed past the stop first. All 523 cases together: +4.2%. Those that had not also doubled in five days did worst: -2.9% (86, t -0.7), against +5.2% (187, t 2.9) in the test years.
- One trade in seven loses more than 40%. The worst 5% lose 54% on average.
- Borrowing: 150% a year was charged (50% for stocks that normally trade $20M+). At 300% the trade makes +3.1%, at 500% it loses 0.9%. It does not hang on tiny stocks: +6.1% under $5M a day before the spike, +7.6% at $5M to $20M,
  +5.3% above $20M (109 cases, t 2.6).
- One session later the entry makes less than half as much (+2.5%, t 1.5). Splits nearby do not explain it (313 cases without: +6.2%). Without those that had also doubled in five days: +5.2% (187, t 2.9).
- Computed a second time from scratch, by a reviewer who had not seen the code: +5.8% (305, t 3.3) with a slightly different count of cases. It passes in all 25 mixes of $4 to $6 and $15M to $25M, and without its five best trades (t 2.9). Since October 2025
  it passes in none of the 25.
- Companies delisted since are missing.

**Built** (`src/tradebot/scan.py`): after the close the day's halts are read from the feed. Nobody buys such a stock for 28 days (a week at first, `doubled.md`). The ones that closed up are shorted at the next open if Interactive Brokers lists shares at 200% a year or
less, with about 1% of the account, stop at +50%, five sessions, at most six at a time. **How it is judged:** after 30 live trades the average must be above zero after costs, or the short goes; the warning stays.

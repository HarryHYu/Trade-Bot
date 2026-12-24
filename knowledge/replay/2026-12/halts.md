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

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

June 2021 to September 2025, 1,087 of 1,087 days downloaded.

| | Cases | Mean | 2021 | 2022 | 2023 | 2024 | 2025 |
|---|---|---|---|---|---|---|---|
| **1. Warning:** any LUDP halt, against similar stocks | 473 | **-10.7%** (t -8.4), 69% did worse | -5.2 | -8.5 | -12.0 | -13.6 | -12.3 |
| **2. Short:** halted and up that day, after costs | 351 | **+7.2%** (t 4.2), 68% won, worst -113% | +4.3 | +8.2 | +5.9 | +8.6 | +7.8 |

Doubts looked at afterwards:

- **It paid almost nothing lately.** The same short on October 2025 to December 2026, the stretch the idea came from: **+0.8% a trade (179 cases, t 0.3)**, although these stocks still did 10% worse than similar ones. More of them were
  squeezed past the stop first. All 530 cases together: +5.0%.
- One trade in seven loses more than 40%. The worst 5% lose 60% on average.
- Borrowing: 150% a year was charged (50% for stocks that normally trade $20M+). At 300% the trade makes +4.2%, at 500% nothing. It does not hang on tiny stocks: +6.9% under $5M a day before the spike, +8.4% at $5M to $20M,
  +7.2% above $20M (110 cases, t 3.7).
- One session later the entry makes half as much (+3.6%). Splits nearby do not explain it (325 cases without: +7.4%). Without those that had also doubled in five days: +6.4% (190, t 3.7).
- Companies delisted since are missing.

**Built** (`src/tradebot/scan.py`): after the close the day's halts are read from the feed. Nobody buys such a stock for a week. The ones that closed up are shorted at the next open if Interactive Brokers lists shares at 200% a year or
less, with about 1% of the account, stop at +50%, five sessions, at most six at a time. **How it is judged:** after 30 live trades the average must be above zero after costs, or the short goes; the warning stays.

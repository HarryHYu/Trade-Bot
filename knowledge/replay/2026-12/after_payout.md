# The days around a large dividend in the US

28 December 2026. In short: before the day nothing happens. In the five sessions after it, shares lag the market by about 1%. That is real, but with the days the bot can find by itself too little is left after costs. So: no trade, a "do not buy that week" for the readers, and the cases are written down with their real borrowing fees until the end of 2027.

## Before the day: nothing
Dividend of 2.5% or more, bought ten sessions before, sold at the opening of the day on which a buyer no longer gets it. 1,309 cases since 2017: 0.0% against the market. Only a freshly declared one-time dividend helps (`kinds_of_news.md`). In Hong Kong it is different (`hk_dividends.md`).

## After the day: about 1% behind in five sessions
Sold short at the opening of the day, bought back at the opening of the sixth session. Dividends of 2.5 to 25% of the price, share price $5 or more, $5M a day or more, home companies.

| | cases | against SPY and IWM | t |
|---|---|---|---|
| October 2017 to 2026, where it was seen | 1,355 | -1.0% | |
| 2004 to September 2017, rule and pass mark written before the prices were loaded | 1,222 | -1.1% | -6.4 |
| Australia, 1.5% or more | 1,178 | -0.85% | -6.1 |
| foreign companies in the US, Hong Kong, Nordic countries | | nothing | |
| turn of the year (26 December to 3 January) | 200 | +0.3% | |

The same in mortgage lenders, property companies and ordinary ones. Likely reason: who wanted the payment sells once it is safe, and for a week nobody new has a reason to come.

## Can the bot earn it? No
It has to know the day beforehand. Two ways: the company's own paper (8-K) names it, or the share has gone without a dividend on the last session of a quarter three times running. Test on January 2018 to June 2025, 863 cases, 2,092 papers read by the bot's own reader; marks written before:

| | asked | found |
|---|---|---|
| all cases the bot would have found (503) | -0.6% or less | -1.25% |
| t | -2 | -2.7 |
| before 2022 / since 2022 | both below zero | -2.4% / -0.5% |
| without the 5% best cases for a short | -0.4% or less | **-0.25%: failed** |

So the average hangs on few cases, many of them in spring 2020 (that year: -4.5%), and since 2022 it is about what trading and borrowing cost. In July 2025 to December 2026 the cases found lagged by only 0.2 to 0.6%, those the reader missed by 2%: probably chance, for in the older years there was no such difference (-1.25% and -1.7%).

## What the bot does
- `src/tradebot/payouts.py` reads record day and amount out of every 8-K (right in 9 of 10 papers that name them), `config/strategy.yaml`, block `after_payout`, `trade: false`: each case is written down with the fee it would cost to borrow, no order.
- The readers' table says: do not buy in that week.
- 31 December 2027: looked at again. Traded only with -0.6% or more behind after fees, on 60 cases or more.

## Weak points
Only companies that still trade today. Foreign companies were sorted out by name, some slipped through. Until 27 May 2024 the day was one session before the record day; the test takes that into account.

Programs: `after_payout_find.py.txt` (what the reader finds), `after_payout_score.py.txt`, marks as written before: `after_payout_rule.md`.

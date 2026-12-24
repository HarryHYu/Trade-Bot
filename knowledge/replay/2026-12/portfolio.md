# The three rules together, as the account would have felt them (24 Dec 2026)

**"Doubled" stopped trading on 24 December 2026** (it failed its test on the corrected prices, `doubled.md`). The other two together: about **+1.5% a year**, last table below.

June 2021 to 22 December 2026, with the live sizes (new shares: 0.5% of the account at a stop two daily ranges away; doubled: 1.5% of the account; halted: 1%), the live limits (8, 5 and 6 at a time, one position per stock),
stops, 0.6 to 1% costs, borrowing at 50 to 100% a year on every trade and the index hedge. Valued at every close.

The price table was corrected on 24 December 2026: stocks that merged their shares later had passed the $5 mark wrongly. Of 3,439 signals about 390 went out. All numbers here are computed again. Before, the three together stood at +10.6% a year (2021 +2.2, 2022 +8.8, 2023 +6.0,
2024 +2.6, 2025 +24.4, 2026 +14.6). When a day brings more stocks than places, chance decides who gets the last one; that alone moves the result by about half a point a year either way, so the numbers are now the average of 200 such orders.

| | Trades | A year | Worst fall | Months up | 2021 | 2022 | 2023 | 2024 | 2025 | 2026 |
|---|---|---|---|---|---|---|---|---|---|---|
| New shares | 537 | +2.0% | -7.2% | 55% | 0.0 | +4.2 | -1.0 | -4.9 | +7.1 | +5.9 |
| Doubled | 606 | +7.1% | -4.6% | 61% | -0.1 | +7.6 | +6.8 | +6.2 | +10.8 | +8.0 |
| Halted | 496 | +4.4% | -5.2% | 66% | +2.8 | +3.0 | +2.5 | +8.8 | +6.0 | +1.5 |
| **All three** | 1,321 | **+8.6%** (t 2.7 by week) | -6.8% | 69% | +1.6 | +8.1 | +5.1 | +5.2 | +11.2 | +16.4 |
| **New shares and halted** | 999 | **+5.5%** (t 2.6 by week) | -5.6% | | +2.8 | +6.5 | +1.7 | +1.0 | +10.3 | +8.0 |

All three, if only half of the stocks can be borrowed: +5.2% a year (nine draws in ten between +3.0 and +7.8, depending on which half). If only a quarter: +2.8% (+0.6 to +4.9). Worst single trade -2.0% of the account, worst day -2.4%.

**Read this with care.** Which stocks could be borrowed, and at what fee, is not in any free data, and the ones that fall hardest are the ones everybody wants to short. "Halted" passed a test on years it was not found on; "doubled" no longer does with the corrected price table (+3.3%, t 1.4, `doubled.md`). And
the years since are part of this table and were used to find them; the list of forms for "new shares" was cut after seeing all of it. Expect less than the table. The live log now records, for every case, whether there were shares and at what fee.

## Do the profits come only from stocks nobody could borrow? (24 Dec, `score_fails.py.txt`)

Old borrow lists are not free, but the SEC publishes how many shares were sold and not delivered. Those pile up where shares are hard to borrow. The rule shorts, after costs, split by the largest number of undelivered shares in the six sessions before entry, against a normal day's volume:

| A trade, five sessions | June 2021 to September 2025 | Since October 2025 |
|---|---|---|
| Few (under 1%) | +4.1% (565, t 2.4) | +2.2% (250, t 0.8) |
| Many (1% or more) | +4.9% (511, t 2.9) | +8.8% (290, t 3.5) |

**More than half of the profit sits where borrowing was probably hard,** most clearly since October 2025. What is left in the easier stocks is positive in both periods, but not certain. The account with all three rules and only the easier stocks: **+4.0% a year** (t 1.9 by week), worst fall -5.4%;
2021 +2.2, 2022 +5.6, 2023 +1.1, 2024 +5.5, 2025 +4.2, 2026 +3.7.

Two mistakes were corrected here on 24 December 2026, and they nearly cancel out. The price table, as above, took profit away. And the normal day's volume was in today's shares while the SEC counts the shares of the day, so a stock that merged its shares later looked hard to borrow because it was going to fall:
put right, the easier account gained again (+3.5% before both). Before, the table read +2.6% (527, t 1.7) and +2.7% (230, t 1.1) for few, +6.3% (740, t 4.0) and +7.9% (311, t 3.1) for many.

**Without "doubled", as the bot trades since 24 December 2026** (200 orders each):

| New shares and halted | A year | Worst fall | 2021 | 2022 | 2023 | 2024 | 2025 | 2026 |
|---|---|---|---|---|---|---|---|---|
| everything borrowable | +5.5% (t 2.6) | -5.6% | +2.8 | +6.5 | +1.7 | +1.0 | +10.3 | +8.0 |
| a quarter borrowable | +1.4% (t 1.4; nine draws in ten 0.0 to +2.6) | -4.3% | +0.8 | +1.8 | +0.5 | +0.4 | +2.2 | +2.1 |
| only the easier stocks | +1.7% (t 1.3) | -4.3% | +3.3 | +3.0 | -1.5 | +1.7 | +2.5 | +0.2 |

So about **+1.5% a year** is the honest expectation until the live log says otherwise, and +5.5% is the ceiling. In the dress rehearsal, with the bot's own code, the last year without "doubled" came out at about zero (`rehearsal.md`, at the end). The split by undelivered shares is a stand-in, not a borrow list: fails also come from slow deliveries by sellers who owned the shares. The live bot only counts a short when the broker's list shows shares, and writes down the fee: after 30 trades a rule that
says more than this table.


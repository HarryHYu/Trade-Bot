# The three rules together, as the account would have felt them (24 Dec 2026)

June 2021 to 22 December 2026, with the live sizes (new shares: 0.5% of the account at a stop two daily ranges away; doubled: 1.5% of the account; halted: 1%), the live limits (8, 5 and 6 at a time, one position per stock),
stops, 0.6 to 1% costs, borrowing at 50 to 100% a year on every trade and the index hedge. Valued at every close.

| | Trades | A year | Worst fall | Months up | 2021 | 2022 | 2023 | 2024 | 2025 | 2026 |
|---|---|---|---|---|---|---|---|---|---|---|
| New shares | 613 | +2.6% | -8.7% | 58% | 0.0 | +6.3 | -0.7 | -6.6 | +10.0 | +5.6 |
| Doubled | 668 | +8.0% | -5.4% | 67% | +0.3 | +6.0 | +7.5 | +1.8 | +23.5 | +5.2 |
| Halted | 521 | +5.3% | -5.2% | 67% | +3.0 | +3.7 | +2.5 | +9.6 | +8.6 | +1.8 |
| **All three** | 1,462 | **+10.6%** | -7.4% | 72% | +2.2 | +8.8 | +6.0 | +2.6 | +24.4 | +14.6 |

If only half of the stocks can be borrowed: +5.9% a year (+3.7 to +9.1, depending on which half). If only a quarter: +3.5% (+2.3 to +5.6). Worst single trade -2.0% of the account, worst day -2.5%.

**Read this with care.** Which stocks could be borrowed, and at what fee, is not in any free data, and the ones that fall hardest are the ones everybody wants to short. "Doubled" and "halted" passed tests on years they were not found on, but
the years since are part of this table and were used to find them; the list of forms for "new shares" was cut after seeing all of it. Expect less than the table. The live log now records, for every case, whether there were shares and at what fee.

## Do the profits come only from stocks nobody could borrow? (24 Dec, `score_fails.py.txt`)

Old borrow lists are not free, but the SEC publishes how many shares were sold and not delivered. Those pile up where shares are hard to borrow. The rule shorts, after costs, split by the largest number of undelivered shares in the six sessions before entry, against a normal day's volume:

| A trade, five sessions | 2022 to September 2025 | Since October 2025 |
|---|---|---|
| Few (under 1%) | +2.6% (527, t 1.7) | +2.7% (230, t 1.1) |
| Many (1% or more) | +6.3% (740, t 4.0) | +7.9% (311, t 3.1) |

**More than half of the profit sits where borrowing was probably hard.** What is left in the easier stocks is still positive in both periods, but no longer certain. The account with only the easier ones: **+3.5% a year** instead of +11.7% (worst fall -6.0%; 2023 -2.1%, 2024 +0.9%).

So +3 to +4% a year is the honest expectation until the live log says otherwise, and the figure at the top is the ceiling. It is a stand-in, not a borrow list: fails also come from slow deliveries by sellers who owned the shares. The live bot only counts a short when the broker's list shows shares, and writes down the fee: after 30 trades a rule that
says more than this table.


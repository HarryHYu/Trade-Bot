# New shares in wild stocks: a rule that needs no AI

**Found** (24 Dec 2026) on every SEC filing of 5,125 US companies from October 2025 to December 2026, 103 filing types, entry at the first open after the filing, exit at the fifth close,
compared with the 15 stocks most alike that day (traded value, daily swing, 5- and 20-day run, opening gap) that had no such filing in the last ten sessions.

A stock that swings 6% or more a day, trades $20M+ a day at $5+, and files to issue new shares (S-1, F-1, S-3, F-3, 424B5, 424B4, POS AM, a registration
going effective, or an 8-K with item 3.02) then falls **5.8% more than its lookalikes** in five sessions: 365 cases, 67% fell more, all five quarters negative (-3.5, -6.4, -8.1, -6.2, -3.3).
In stocks that swing less than 6% there is nothing. The same stocks on other days do not fall (-0.4%).

Tested and dropped on the way: insider buying (CEO or CFO buying $50,000+ made +1.7% in October 2025 to March 2026 and +0.3% in the following nine months).

## Test on unseen years (written before the data was downloaded)

The 6% line was picked after seeing the data above, so the rule is now fixed and run on **January 2022 to September 2025**.

- Forms: S-1, S-1/A, F-1, F-1/A, S-1MEF, S-3, F-3, 424B5, 424B4, POS AM, EFFECT. (8-K items are not in the SEC's quarterly index, so 3.02 is left out.)
- 20-day average traded value $20M+, price $5+ at the time (later splits undone), 60-day average daily move 6%+, one case per stock per ten sessions.
- Only the filing date is known, so entry is the open of the session after that date; exit at the fifth close; moves capped at 60%.
- Compared with the 15 nearest stocks as above.

**Passes if** the mean is below zero with t under -2 (weeks as the unit) and at least 10 of the 15 quarters are negative. If it passes, the bot may short on it at the smallest size and
readers are told the number. If not, nothing is built.

Known limits: today's list of stocks leaves out companies that were delisted since, which makes the fall look smaller, not larger; borrowing costs are not in the numbers.

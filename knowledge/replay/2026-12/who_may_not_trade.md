# When some people may no longer buy or sell short: what does the share do?

The strongest find of the day was a group that loses the right to buy (Hong Kong shares dropped from the mainland buyers' list, `hk_removed.md`). These tests ask whether other such days work the same way. Every rule was written before the first return.

## Tokyo: buying on credit gets dearer, or short selling is stopped (28 December 2026, 15:03 UTC)

All 1,821 notices of Japan Securities Finance since April 2023, plus a list of deposits from 2019. Return of ten sessions from the next opening against the ten most similar shares of the same day, before costs. "Large" = 3 billion yen a day.

| what happens | cases | average | t | half are below | to the middle of the years / since | verdict |
|---|---|---|---|---|---|---|
| credit buyers must put down more, large | 127 | 0.0% | 0.0 | -1.9% | +1.0 / -1.0% | short: -0.7% after costs, **fails** |
| the same, smaller | 415 | -1.4% | -1.0 | -5.2% | -0.6 / -2.2% | nothing |
| short selling stopped, large | 50 | -2.4% | -1.0 | -1.1% | -0.7 / -4.2% | buying: -3.0%, **fails** (no squeeze) |
| the same, smaller | 1,211 | -1.4% | -2.7 | -2.3% | -2.9 / 0.0% | nothing |
| the extra deposit is **lifted**, large | 138 | -5.4% | -2.7 | -9.5% | -6.0 / -4.9% | short +4.7% (t 2.3; 3 was asked), **fails** |
| the same, smaller | 395 | **-5.9%** | **-7.3** | -7.0% | -4.7 / -7.0% | **do not buy** |
| short selling allowed again, large | 65 | +2.7% | 1.0 | -0.2% | +3.4 / +2.0% | nothing |

- **Not like Hong Kong.** Buying gets dearer, but it is not forbidden, and part of the fall (1.5% on average by the first opening, 3.3% by the first close) is gone before anybody can act on the notice.
- **The surprise:** the share falls after the brake is taken off, in every year since 2019. The brake is lifted when the excitement has died down, and it goes on dying. Other hot shares of the same day did 6.2 points better (small ones).
- A short on it is hardly possible: only 61 of the 138 large ones can be borrowed today, and those that could be borrowed without a stop in force showed nothing (16 cases).
- Weak spots: prices of companies that no longer exist are missing (21 to 187 a group), the lists of what can be borrowed are today's.

Script: `score_tokyo_credit.py.txt`.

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

## Korea: credit buyers shut out, then let back in; three days of auctions only (28 December 2026)

The exchange marks shares that rose too fast (투자경고, "investment warning"): no buying on credit, the full price in advance. Later it lets them go. A second brake (단기과열, "overheated") allows only one auction every half hour for three days.
The lists of past notices are closed to scripts, so the days were rebuilt from the published arithmetic on closing prices: 18 of 19 shares rebuilt as warned on 28 December really carry the mark, 7 of 7 auction dates in the press fit. 2018 to
November 2026, against 20 similar shares, rule and guess written first.

| bought at the opening of | cases | sessions | before costs | after costs | t | half are below |
|---|---|---|---|---|---|---|
| the first free day after the warning | 1,444 | 5 | +0.2% | -0.7% | -0.7 | -3.8% |
| | | 20 | -1.0% | -1.8% | -1.3 | -7.4% |
| the first day of auctions only | 1,441 | 3 | +1.2% | +0.4% | 0.9 | -0.8% |
| the first normal day after them | 1,443 | 5 | -0.8% | -1.7% | -2.8 | -4.3% |

- **No trade.** Letting buyers back in brings no jump: everybody can work out the release days ahead, and only about one KOSDAQ share in six may be bought on credit at all.
- **Do not buy into the warning** (seen afterwards, no rule for it): from the opening of its first day -4.5% in five sessions (1,413 cases, t -3.5), about half of it is the usual fall after such a run.
- The third brake, a one-day ban on short selling, cannot be tested: the daily short sales are published only where scripts are not allowed.

**All of it together, Hong Kong, Tokyo, Korea:** a brake that makes buying dearer or slower moves nothing one could earn. What paid was a group that may not buy AT ALL from a set day on and has to be replaced by others (Hong Kong's removals). And a share that has
just been released from a brake is not cheap: it falls on in Tokyo and does nothing in Korea.

Script: `score_korea_brakes.py.txt`.

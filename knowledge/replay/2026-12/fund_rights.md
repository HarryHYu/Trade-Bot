# A listed fund sells new shares to its own holders: do not hold it, perhaps short it

28 December 2026. Listed funds (closed-end funds and lenders like them) sometimes give every holder the right to buy new shares below the market price until a set last day. Lists of such offers come from the SEC's own full-text search and from 805 papers read by script;
funds that no longer exist are missing.

**First rule (written before any price): buy after the last day, hold 20 sessions.** Failed: +0.1% against similar funds (79 cases, t 0.2).
**Written down beside it: the share DURING the offer.** That was large, so a second rule was fixed and tried on offers nobody had looked at.

The rule: short at the opening of the second session after the record day (earlier the share loses the right itself, and a short seller owes that right to the lender), out at the close of the last day. $3 and more, $1M a day and more, against the 20 most similar other funds.

| | cases | short earns, before costs | t (months) | better than similar funds |
|---|---|---|---|---|
| 2018 to 2026 (where it was found) | 75 | +3.4%, **+2.9%** with the distributions a short seller has to pay | 5.2 | 73% |
| of these since 2022 | 46 | +2.6% with distributions | 3.6 | 72% |
| **2004 to 2017 (the check)** | 41 | **+5.0%** with and without distributions | 5.3 | 83% |
| of these to 2010 / since | 20 / 21 | +6.9 / +3.2% | 5.6 / 2.9 | 85 / 81% |
| the same funds, 60 sessions earlier | 31 | -0.2% | -0.1 | 45% |

About 18 sessions each. Asked for in the check: 40 cases, +2.0%, t 2.5, 65%, both halves above zero: **passed**, with one reservation: four of the 41 are from the last quarter of 2017, which the first count had partly seen (without them 37 cases, +5.8%).

**Why it should last:** the amount is large (often a third of all shares), it is sold below the market, every holder must act or lose out by one known day, and the holders of such funds are private savers who hold them for the distribution. It is new supply with an end that everybody can see, like the other two rules that passed.

**Not a trade yet.** Costs are about 0.6%, and nobody has checked what it costs to borrow such a fund while the offer runs. The bot stores the lending fees every evening from 28 December on. It becomes a trade only if +1.5% is left after costs and the real fee: with 18 sessions that means a fee of about 10% a year or less, in a year with 14 or 15 offers.
**For everybody else:** do not buy or hold such a fund between the paper and the last day; buying afterwards earns nothing either.

Next likely one: Gabelli Utility Trust (GUT) filed the papers for a new shelf on 21 December 2026 with the form for such an offer left blank. Scripts: `score_fund_rights.py.txt`, `score_fund_rights_2004_2017.py.txt`.

## Do ordinary companies abroad fall the same way? (28 December, 16:31 UTC)

Rule first (`score_rights_abroad.py.txt`): short from the second session after the share trades without the right to the close of the last day, against 20 similar shares, before borrowing costs. Asked for: 40 cases, +2.5% after 1% costs, t 2.5.

| | cases | short earns before costs | middle | right | t | false dates |
|---|---|---|---|---|---|---|
| Sweden, Norway, Denmark, Finland | 47 | +1.3% | +0.6% | 51% | 1.1 | +1.4% |
| Australia | 136 | -0.2% | +0.4% | 54% | -0.2 | -0.2% |
| Hong Kong | 35 | +2.9% | +4.0% | 69% | 1.7 | -0.7% |

**None passes.** Buying after the last day earns nothing either (-2.7, -1.1, +1.6%). Hong Kong points the same way as the funds but with too few cases. The big drops came on the day the right was split off, before our entry. Why abroad differs from the American funds is a guess, not counted: there the holders are
private savers and nobody promises to take what is left, abroad banks or large holders often guarantee the sale beforehand. Companies that no longer exist are missing.
Running now and large enough to follow on paper: China Resources Land (1109.HK, last day 22 January) and New World Development (0017.HK, from 8 January to 29 January, holders vote on 6 January).

Five American fund offers whose record day the script had read wrongly were put right afterwards: with them 80 cases since 2018, +3.3% before distributions (t 6.4).

**Ordinary American companies** (rule written first, 16:23 UTC; `score_rights_us.py.txt`): 35 such offers since October 2017, but only 9 traded $1M a day and have prices: short +7.7%, 7 of 9 right, t 1.4. Cannot be tested; the direction is the same. The largest: UWM (+10%), Eos Energy (+12%), Summit (+14%).

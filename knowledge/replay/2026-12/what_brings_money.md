# What brings the account money, rule by rule (28 December 2026, 20:50 UTC)

Trades of the past counted with today's rules and today's sizes, after borrowing and after the fees a small account really pays (`fees.md`; an earlier version took 0.6% a trade, which was too little). The two rows of new shares are counted again trade by trade, Hong Kong and halted shares only corrected by the difference in costs ("about"). "A year" is in percent of the whole account.

| rule | trades a year | earned a trade | money in one trade | adds a year, 2021 to 2026 | in 2026 | proven? |
|---|---|---|---|---|---|---|
| New shares, very wild (two days' range 40%+) | 28 (2025 and 2026: 40) | +8.1% | 1.2% | **+2.8%** (from -1.3 to +6.7) | +6.7% | two independent checks |
| New shares, wild (26 to 40%) | 34 | +2.2% | 0.8% | +0.6% | +0.2% | weak, half size |
| Hong Kong, end of the first year | 6 (2026: 18; 2027: about 37, **of which about 10 can be borrowed**, see the end) | about +9% (+13% before costs; an earlier version called that "after costs") | 1.5% | about +0.8%, **only on paper**: a real account of $10,000 could place 5 of 63 (lots, see `fees.md`) | about +3%, only on paper | one test, a second program |
| Halted for moving too fast | 94 | about 0 to +5.5% | 1% | about +3.7% | about +0.7% | passed, much weaker since October 2025 |
| Fund rights offers (**not live**, waits for real borrowing fees) | 15 | about +1.5% | up to 8% | about +1.5% | about +1.5% | passed on older years |
| Closed-end funds over the turn of the year | 1 or 2 | +2.8% | 8% | +0.3% | open | passed |
| Hong Kong shares before a large dividend (**only written down**) | 76, two in three in May and June | +1.1% since 2021 before costs | - | - | - | real, but the fees take it: HK$18 an order |
| Singapore shares before a large dividend (**no trade**) | about 15 | +1.5% since 2021 before costs | - | - | - | real, but the fees take it: S$2.50 an order |
| One-time dividends in the US | 9 | +2.5% | 2.5% | +0.5% | open | passed on older years |
| US shares after a large dividend, short (**only written down**) | about 70 | -1.25% before costs | - | - | - | **failed**: hangs on a few cases, half a per cent since 2022 |
| Everything the scouts and readers think up | - | - | 1 to 8% | not known | not known | **no: 53% of kept ideas right, 59% of the ones thrown away** |

If everything could be borrowed: about +10% a year on paper (about +9% without Hong Kong, whose lots are too large for a real account of this size). About half of a point less since 23:20 UTC: half of the very wild shares may not be sold short at the bid on the day we want in, and an offer above it is not always taken (`fees.md`, last section). If only a quarter could, as an earlier look at undelivered shares suggests may be nearer the truth: about +3%.

**The first real lending list says more than a quarter (Interactive Brokers, 28 December 2026, looked up 29 December).** Every US company that would have been a new-share short in 2026:

| | companies | lent at all | within our limit | middle fee a year |
|---|---|---|---|---|
| very wild (40%+) | 28 | 28 | 22 (150% a year) | 45% |
| of these, filed since 24 August | 7 | 7 | 5 | 102% |
| wild (26 to 40%) | 32 | 32 | 27 (50% a year) | 8% |

The past was counted with 100% a year, so about right for fresh cases. Two things make it look better than it will be: this is the fee of today, not of the day of the filing, when everybody wants the share;
and companies that have vanished are missing. The bot writes down the real fee of every candidate since 28 December; that decides at the end of February. (`score_borrow_new_shares.py.txt`)
Also seen: only three such filings since the middle of September, none since 26 October. When the market is calm the rule waits; 30 closed trades can take until autumn.

**What follows**
1. **Money is not what is missing.** The very wild shorts tie up 1 to 2% of the account on an average day. (On 28 December 35% of the account was in shares bought and 32% in the bet against the market that protects them; almost none of that rests on a counted rule.)
2. **Three things decide:** can the shares be borrowed and at what price (first real list tonight), how soon we may bet more (plan of 28 December: after 30 closed trades), and how many such days we find.
3. **Hong Kong will be the busiest rule of 2027, but only on paper** (added 23:15 UTC: one lot costs $672 in the middle case, the rule puts $150 into a trade). 120 mainland companies listed there in 2026, 68 trade HK$20M a day or more, about 37 of them only in Hong Kong: five in January, seven at the end of March, nine at the end of June. With at most five at a time three would be left out; the limit goes to eight (12% of the account short at most, the stop at 25% makes that 3% lost if all go wrong at once).
4. **All of it is the same thing:** many new shares, large against the daily trading, on a day everybody can see. The ideas of scouts and readers have not shown that they earn anything. So the scouts get weekly searches for exactly this, and free hunting stays free, but small.

5. **Taxes are left out, except in Hong Kong** (10% of each dividend). An American one-time dividend would be cut by 15% for a holder abroad: with real money one sells at the last close before the day, which is what was measured.

Counted with `score_new_shares_account.py.txt` (sizes of today), `hk_lockups.md`, `portfolio.md`, `fund_rights.md`. The past flatters: rules were partly chosen after seeing it.

## Hong Kong after the first real lending list (29 December 2026, 02:00 UTC)

This week five companies reached the end of their first year. Two were too little traded, and for the other three nobody lent a single share (Xunce, 51WORLD, OneRobotics). So the list of 28 December was held against every mainland company listed in Hong Kong since 30 December 2025:

| | companies | lent at all |
|---|---|---|
| trade HK$20M a day or more | 71 | 19 (27%) |
| of these, only in Hong Kong (what the rule trades) | about 37 | 9: Zhipu, Iluvatar, Busy Ming, Sigenergy, Gpixel, Xizhi, Metis, Creality, Crealights |
| trade less | 54 | 5 |

The fees of the nine are 8 to 44% a year, far below our limit; the shares to be had are few (4,000 to 250,000).

**So the 37 trades of 2027 are more likely about ten, and the "+3% a year" about +0.8%.** The number was too high because the test only asked whether the exchange allows a short, not whether anybody lends the share.
It is one evening's list of one broker. A lender may appear shortly before the day, when the old owners get their shares. The bot asks on the evening before, at the opening, for three hours after it, and once more for the next day.
One more reason to expect less: in the 63 old cases the most heavily traded third earned the short only +3.4% in five sessions, the other two thirds +10.5% and +12.3% (21 cases each, so this can be chance). Large companies are the ones that are lent.
Cases nobody lends are still written down and followed, because they show whether the reason is right. (`score_hk_lending.py.txt`)

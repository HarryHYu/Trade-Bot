# Nobody here buys a share that swings by half its price (29 December 2026)

**Why asked:** the short on new shares works in the wildest shares, and there a *buy* without any filing lost 9.8% in ten sessions. Nothing stopped the readers, the finds or Opus from buying such a share.
**Fixed before the count:** every US share since 2018, every tenth session, with or without news; bought at the next opening, 5 and 10 sessions, against the index IWM, 0.6% costs. Ban if -4% or worse in ten
sessions, t beyond -2.5, both halves below zero, more than half lost, still below zero without the five worst. My guess: from 50% on, not from 40%. (Wrong: both.)

Range = two normal days (2 ATR, 20 sessions) in % of the price. The last two columns leave out what our other bans already stop (up 20% in a day or 50% in five sessions).

| shares | range | cases | 10 sessions | t (months) | to 2022 / since | won | **left after our bans** | t |
|---|---|---|---|---|---|---|---|---|
| $5+, $20M+ a day | 50%+ | 726 | -15.0% | -6.9 | -10.8 / -17.3% | 24% | **-9.4%** (477) | -4.4 |
| | 40 to 50% | 948 | -9.1% | -5.2 | -4.5 / -14.2% | 29% | **-5.5%** (628) | -3.2 |
| | 33 to 40% | 1,419 | -4.9% | -2.5 | -2.2 / -9.0% | 36% | -0.4% (1,033) | -0.2 |
| | 26 to 33% | 2,893 | -2.3% | -1.8 | 0.0 / -5.9% | 41% | | |
| | 20 to 26% | 7,266 | -0.1% | -0.2 | +0.5 / -1.1% | 44% | | |
| $1+, $2M to 20M | 50%+ | 1,716 | -10.5% | -7.8 | -6.2 / -11.6% | 28% | **-7.1%** (1,324) | -4.6 |
| | 40 to 50% | 2,902 | -6.7% | -6.2 | -3.4 / -7.9% | 31% | -3.9% (2,240; to 2022 +0.9%) | -3.0 |

**Decision:** no buying from 40% in the larger shares, from 50% in the smaller ones (`no_long_too_wild` in `config/strategy.yaml`, `facts.too_wild`); the readers see the sentence too. A stop does not change the numbers.
**What it costs us:** nothing so far. Of 2,250 old cases in which both readers leaned long, not one was in a share with a range above 33%. It protects the newer ways in: finds, emergencies, insider and dividend buys.
**What it is not:** a short. The same shares sold short without a paper: -0.6% after the loan and the stops (`new_shares.md`). Prices of living companies only: the truth is worse for buyers.
Scripts: `score_too_wild.py.txt`, `score_too_wild_left.py.txt`.

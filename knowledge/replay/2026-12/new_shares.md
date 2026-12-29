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

## Result (24 Dec 2026): PASSED

403 cases on the unseen years fell **3.1% more than their lookalikes** (t -3.2, 60% fell more), 10 of 15 quarters negative, just the number asked for. The effect is smaller than the 5.8%
that prompted the test, as expected. It is not steady: from the second quarter of 2023 to the end of 2024 only two of seven quarters were negative.

**The price table was corrected on 24 December 2026,** after this test. It had left out share mergers that came after the end of the price file, so stocks that fell later and then had to merge their shares looked dearer than they were
and got past the $5 line. Every number for 2015 to September 2025 on this page is counted again without them. Before, this test read 490 cases, -3.4%, t -3.6, 11 of 15 quarters. All decisions on this page stay as they were.

| | Cases | Against lookalikes |
|---|---|---|
| Swing over 6% a day (the rule) | 403 | -3.1% |
| Swing 4 to 6% | 187 | -0.8% (could be chance) |
| Swing under 4% | 1,982 | 0.0% |

**As a trade** (short at the next open, stop 2 average daily ranges away, out after five sessions, 0.6% fees, borrowing at 50% a year, index hedged): +1.7% each in
2022 to 2025 (t 1.8) and +4.7% since (t 4.1). About 60% win. One in twenty loses 24 to 27% or more and the worst about 100%, because the price can jump past the stop overnight.

**Not tested on the old years:** 8-K item 3.02 (unregistered sales), which the SEC's index does not list. In the newer data it gave -5.7% on 120 cases, and the live rule includes it.
The stop and the five sessions were looked at on both periods, so treat those two choices as mildly fitted. Holding 8 to 10 sessions looked better still, and is left for later.

**Built** (`src/tradebot/newshares.py`): shorts at the smallest size, at most 8 at a time; nobody buys such a stock for 28 days (7 at first, `doubled.md`); the readers are told; the simulator now charges borrowing.
Funds are left out: they issue shares every day. **How it is judged:** after 40 live trades the average must be above zero after costs, or it goes.

## Second check, fixed before the data arrived (24 Dec): 8-K item 3.02 on the old years

The live rule also acts on 8-Ks with item 3.02 (unregistered sales), which the first test could not cover. The SEC's per-company lists do carry the items and exact times, and are being
downloaded now. Same rule, January 2022 to September 2025: swing 6%+, $20M+ a day, $5+, one case per stock per ten sessions, entry at the first open after the filing was accepted,
exit at the fifth close, against the 15 nearest stocks without any new-shares filing in ten sessions. **Item 3.02 stays only if the mean is below zero with t under -2.**
Known gap: companies with more than about 1,000 filings since then are cut off at the older end.

## Third look, fixed before the data was opened: 5 or 10 sessions?

On the 2015 to 2021 cases, the same trade (stop 2 average daily ranges away, 0.6% fees, borrowing at 50% a year, index hedged) held for 5 and for 10 sessions. The live rule changes to 10 only if the
10-session mean is at least 1 point higher **and** its t is at least as high.


## Results of the second check and the third look (24 Dec)

**8-K item 3.02, January 2022 to September 2025: passed, stays.** 170 cases, -3.8% against lookalikes, t -2.4, 66% fell more (215, -4.8%, t -3.3 before the price table was corrected). Where no other new-shares form was filed: 139 cases, -3.9% (t -2.4).

**All forms, January 2015 to December 2021: weak.** 520 cases, **-0.6%** (t -0.7), 14 of 27 quarters negative. By the rule written beforehand it stays, because the mean is below zero, but that is not
support: as a trade (stop, fees, borrowing at 50%) it **lost 1.4% each** in those years. Holding 10 sessions was no better there (-1.8%), so five stays.

The forms are very different, and the ranking is similar in all three periods:

| Against lookalikes | 2015 to 2021 | 2022 to Sep 2025 | since Oct 2025 |
|---|---|---|---|
| S-1, F-1 and amendments | -3.7% (85) | -4.7% (94) | -8.5% (55) |
| Registration effective | -2.8% (158) | -3.6% (139) | -5.8% (79) |
| 8-K item 3.02 | not available | -3.8% (170) | -5.4% (128) |
| 424B5, 424B4 | -1.0% (370) | -4.6, -8.7% (231) | -4.0% (155) |
| S-3, F-3 | +1.2% (67) | +0.6% (68) | -6.4% (42) |
| POS AM | +5.1% (28) | +0.5% (29) | -8.7% (13) |

**Change on the live bot:** it now shorts only on the first three lines (173, 323 and 222 cases: -2.6%, -3.8%, -6.3%; t -2.3, -3.2, -4.6). A 424B only stops the desk from buying. S-3 and POS AM are ignored.
**This cut was made after seeing the table**, so the numbers flatter it. As a trade: +1.3% (t 1.0), +1.6% (t 1.3) and +4.5% (t 2.6). With borrowing at 150% a year nothing was left before October 2025, so
it trades only when the listed fee is 100% or less. What the rule skips for lack of shares is still tracked on paper.

## Only the really wild ones? (24 Dec, 01:58 UTC, written before 2015 to 2021 was split this way)

**Where it came from.** A dress rehearsal ran the live trading code through past months with a moved clock. One short (REPL, July 2026) lost 2.5% of the account overnight. Its position was large because its
last 14 sessions had been fairly calm. Splitting all 540 shorts since January 2022 (627 before the price table was corrected) by the average daily range of the 14 sessions before the entry, as a share of the price (after 0.6% fees and borrowing at 50% a year):

| Average daily range | 2022 to Sep 2025 | since Oct 2025 |
|---|---|---|
| under 10% | -1.9% (95) | -0.1% (63) |
| 10 to 15% | -1.6% (93) | +0.8% (82) |
| 15 to 20% | 0.0% (56) | +6.7% (26) |
| over 20% | +10.3% (76) | +15.6% (49) |

All of the profit is in the third with the widest range, and because the size is set by the range, the other two thirds get the larger positions.

**Test on 2015 to May 2021** (the 221 shorts of the narrower rule, same costs, stop at 2 average ranges, five sessions). **Pass:** the shorts with an average range of 15% or more made at least +2% each, and at least
3 points more than the rest. **What follows.** Pass: only stocks with an average range of 15% or more are shorted after such a filing; the rest are still banned from buying and tracked. Not passed: nothing is
shorted differently, but no position may be larger than 1.5% of the account.

**Result (24 Dec): not passed.** With the index hedge the 67 shorts with an average range of 15%+ made +1.9% each, the other 105 +0.9%; without it +1.0% and +0.6%. The steep slope since 2022 was not there before.
These shorts run to December 2021; up to May 2021, as the test was written, the wide ones lost 0.6% each (39) and the rest made +1.3% (81), so it fails more clearly.
Nothing is shorted differently. The position limit of 1.5% of the account is in (`max_position_pct` under `new_shares: exits`): over the 540 shorts since 2022, at the live size, it moves the total
from +7.2% to +10.8% of the account and the worst single loss from -2.1% to -1.7%, so it costs nothing.

## How sure is it still? (24 December 2026, after the price table was corrected)

It stays, because it passes the marks that were fixed for it, but there is no room left: 10 of 15 quarters were asked for and 10 came. After costs the older years were never far from zero (t 1.0 in 2015 to 2021, 1.3 in 2022 to September 2025).
In 2024 the rule did nothing (-0.6% against lookalikes, 110 cases). At the live size with the 1.5% limit all shorts since 2022 add up to +10.8% of the account, and +8.9 of that comes from the months since October 2025, the period in which the rule was found.
So the live record decides. It is judged after 30 closed trades, like the other rules.

## Smaller companies: they fall as much, but the short does not pay (28 December 2026)

Rule written at 13:49 UTC, before any trade was simulated; that the shares fall was known. Same filings (S-1 family and private sales, 8-K item 3.02), swing 6%+, price $5+, since 2018, hedged with the Russell 2000 (IWM), stop two daily ranges.

| dollars traded a day | trades | ten sessions, after costs and borrowing | without the best 5% |
|---|---|---|---|
| 20M+ (the live rule's group) | 625 | **+5.9%** (t 5.4; +4.7 to 2021, +6.6 since) | +3.1% |
| 5 to 20M | 296 | +1.9% (t 1.2) | -1.2% |
| 2 to 5M | 213 | -4.2% (t -1.9) | -7.4% |

Asked for: +3%, t 2.5. **Not passed, the rule's lower limit stays at $20M a day.** Spreads and lending fees eat it (assumed: 1.5% and 100% a year, 2.5% and 150%).

What it is good for: against similar shares these smaller ones lose 4.6% in five sessions and 12% in twenty (1,456 filings, $1+, $2M+ a day, both halves). So from 28 December **nobody at the desk buys them for 28 days** after such a filing
(`smaller` in `newshares.py`); until now the ban covered only the larger ones. Prospectuses (424B4, 424B5) of such companies count as a warning for a week, as before for larger ones.

Script: `score_new_shares_small.py.txt`.

## The prospectus itself (424B5, 424B4) as a short: no (28 December 2026)

Rule and mark written at 14:00 UTC, before any trade was simulated. Same trade as the live rule, held ten sessions, but only cases without an S-1 or a private sale of the same company in the ten sessions before, since those are traded already.

| filing | trades | after costs | to 2021 | since 2022 |
|---|---|---|---|---|
| 424B5, 424B4 (final papers of a sale) | 378 | +0.6% (t 0.5) | -2.6% | +3.2% |
| 424B3 (resale by earlier investors) | 108 | -3.8% (t -1.9) | -6.8% | -1.7% |
| S-3, F-3 (permission for later) | 90 | +1.7% (t 0.6) | -1.7% | +3.8% |

Asked for: +3.5%, t 3, both halves +2%. **Not passed; they stay a warning not to buy.** Why weaker: a prospectus comes when the sale is done and priced, often at the day's low; the S-1 says that a sale is still to come. What has not happened yet is what pays.
Script: `score_prospectus_short.py.txt`.

## Which private share sales make a wild share fall? (28 December 2026)

Rule and guess written at 14:01 UTC, before anybody had read a text. All 524 reports of item 3.02 since 2018 by wild shares ($5+, swing 6%+, $2M+ a day). Four readers filled in a form (`form_private_sales.md`) without name, date or price; a second reader on 88 of them agreed on the group in 95%.

**Guess:** it falls when somebody will want to sell again (cash from funds, lenders: group A), not when the buyer is bound to the company (sellers of a business, partners, insiders, or a price above the market: group B). **Asked for:** 5 points difference in twenty sessions, t 2, both halves.

| against similar shares | cases | 5 sessions | 20 sessions | to 2022 | since 2023 |
|---|---|---|---|---|---|
| A: funds, lenders | 303 | -4.4% | -13.1% (t -6.1) | -9.9% | -14.6% |
| B: sellers of a business, partners, insiders | 157 | -3.3% | -8.7% (t -3.3) | -10.8% | -7.1% |
| neither (SPAC mergers, old warrants used, staff) | 63 | -10.9% | -22.4% (t -5.8) | -15.8% | -28.2% |

**A minus B: -4.4 points, t -1.3, and nothing to 2022. Guess wrong, the live rule leaves nobody out.** The second guess (worse when the shares are to be registered for resale within 60 days) was wrong too. A share of a company that hands out new shares falls whoever gets them.

Seen afterwards, so hints only:

* **A SPAC merger closes and its shares are handed out: -15.9% in five, -27.2% in twenty sessions** (43 cases, t -5.5; -16% and -37% in the halves). Such shares are often hard to borrow, so perhaps no short, but certainly nothing to buy.
* Holders use old warrants or preferred shares: -21.6% in twenty sessions (24).
* No fall at all: **convertible bonds sold to big funds under Rule 144A** (+0.4%, 36 cases, both halves zero), and shares bought by **insiders** or a parent (+1.7%, 45). The test of all convertible-bond nights is in (513, `forced_dates.md`): after the pricing day the share goes nowhere (+1.0% in ten sessions). So such a filing is no reason for a short. The live rule needs no extra line for it: since it asks for a range of 26%+, 69 of the 79 bond deals drop out by themselves (they had cost a short 1.3% each), and the ten that stay made +2.8%.

Weak: the price was hardly ever stated in a comparable way (463 of 524 "not said"), so "below or above the market" could not be tested.

### Checked at once: every closed SPAC merger (item 5.06)

Rule fixed at 14:14 UTC. 329 first reports of item 5.06 ("no longer a shell") since 2018; short at the next opening, twenty sessions, stop at +50%, borrowing at 150% a year. **Not passed:** larger shares ($20M+ a day) +6.9% (38 trades, t 1.4), to 2021 +1.2%; all from $2M a day **-4.5%** (153).
It is not the SPAC, it is the wildness again: shares that already swung 6% or more a day before the closing **+13.7% (44, t 2.5)**, those that lay still at $10 **-11.9% (108, t -4.4)**: some of them shoot up. The live rule asks for a swing of 6% and gets only the first kind. It stays as it is.

## Do the wildest shares fall anyway, or because of the new shares? (28 December 2026)

Rule and guess written at 14:14 UTC. Shares whose two average daily ranges are 40% or more of the price ($5+, $20M+ a day), 2018 to November 2026. Same short in both groups: next opening, stop two ranges, index hedge, 0.6% costs, borrowing at 50% a year.

| | 5 sessions | to 2021 | since 2022 | 10 sessions |
|---|---|---|---|---|
| filed for new shares (S-1, F-1, EFFECT, item 3.02) | **+9.4% (231, t 4.8)**, 74% won | +6.6% (77) | +10.7% (154) | +10.0% |
| equally wild, no such paper for 20 sessions | -3.1% (1,301, t -1.8) | -5.0% | -1.0% | -4.7% |

**The paper makes the difference: 12 to 15 points (t 5.0 and 4.4).** My guess for the shares without a paper was +4%; wrong, whoever shorts a wild share just for being wild loses money. And in the calmer shares the paper alone earns only 1 to 4%. It takes both: a price that nobody can explain, and somebody who gets new shares at once.

By stop distance, ten sessions: under 26% +4.1 / +3.8% (to 2021 / since), middle +1.9 / +1.3%, over 39% +7.8 / +14.3%.

**What this means for the size.** The bot sizes by the stop (0.5% of the account at two ranges, at most 1.5%), so the best cases get the smallest positions. With the same money in every trade (2% of the account) the same shorts would have made 7.1% of the account a year instead of 3.4, with a worst fall of 7.5% instead of 4.6% (per unit of fall: better, 0.95 against 0.74).
**Not changed yet:** a test on 24 December with older cases (2015 to May 2021, two of the forms) had failed. Two independent checks are running, one of them on 2010 to 2017.
Weak: borrowing fees of the past are not known; the wildest shares are the dearest. At 250% a year the +9.4% would be about +5%.

## The same in other countries? (28 December 2026)

Rule, guess and mark written before the numbers (`score_wild_abroad.py.txt`). First notice of a sale of new shares in 20 sessions, shares above $1M a day, from the next opening, against equally wild shares of the same market without such a notice. Wild = moves 6% or more on an average day.

| | calm (under 3%) | 3 to 6% | **6% and more** |
|---|---|---|---|
| Australia ("Placement"), 5 sessions | +0.2% (186) | -2.4% (116, t -2.9) | **-7.3% (51, t -3.9)**, to 2020 -7.2, since -7.3 |
| Australia, 10 sessions | +0.7% | -2.6% | -7.8% (t -3.3) |
| Hong Kong (placing, general mandate), 5 sessions | -0.4% (1,309) | +0.6% (543) | +3.5% (146); to 2020 +7.7, since -0.4 |
| Nordics (directed issue, rights issue), 5 sessions | -1.3% (111, t -3.0) | -2.5% (20) | too few |

**Australia passes the mark (3 points, t 2, both halves, 40+ cases): the same step pattern as in the United States.** Nothing happens in the first two sessions; the fall comes in sessions 3 to 10, when the new shares are handed out and may be sold. 76% fell more than their peers. False dates 40 sessions earlier: +3.5%. Equally wild Australian shares without a placing rose 0.8%.
Weak: half of the cases are from shares of $1 to 2M a day; above $2M a day -6.4% (27, t -2.5), but +0.3% in the nine cases to 2020. Borrowing small Australian shares is rarely possible.
**Hong Kong fails, and points the other way before 2021** (small companies there place shares with friends of the house).
Used for: a line in the readers' table (do not buy a wild Australian share in the ten sessions after a placing). No short rule.

## Foreign companies that sell new shares through a 6-K (28 December 2026)

They have no item 3.02, so the live rule never sees them. All 1,255 reports of form 6-K by wild shares ($5+, $20M+ a day, swing 6%+) since 2018 were read by machine for the words of a share sale. Rule and mark written first (`score_foreign_sales.py.txt`).

| short, 10 sessions | all | to 2021 | since 2022 |
|---|---|---|---|
| words of a share sale | +5.7% (93, t 2.0) | **-2.5% (39)** | +11.6% (54) |
| any other 6-K | +0.9% (425) | -2.2% | +3.6% |

**Not passed:** both halves had to be above zero. No new rule. Worst single case -67%.

**Does "it takes both, wildness and new shares" hold here too?** Asked before looking. Wildest shares (two daily ranges 40%+ of the price): with a share sale +3.9% in five sessions and +9.3% in ten (23 cases), without one +5.4% and +6.4% (81 cases). **No.** Among foreign companies the wildest shares fell after any report since 2022 (+9 to +11%), and before that they did not (-2%). One step lower (30 to 40%) it does hold (+10.0% against -2.7%, but 13 cases).
So the clean American result (231 against 1,301 cases) has one small sample against it. It counts in the decision on size.

## Two independent checks, a mistake of mine, and a sharper rule (28 December 2026)

**The mistake.** The tests of today took "swing" from a table that holds the average move of the last 20 sessions. The live rule uses the 60-day figure, which lets in far more, calmer shares (at 6%: 2.6 times as many share-days). So the numbers above that start with "swing 6%+" are those of a wilder group than the rule trades. With the right figure and after throwing out eight impossible cases (a share halted all day, prices of another company, a dividend left out) the live rule made **+2.0% a trade in five sessions (823 cases), not +3.7%**.
Counted again with the right figure: the ban on buying smaller companies stands (-3.4% in five sessions, -9.4% in twenty, 2,574 filings, t -6.5 and -10.9); prospectuses, shelf registrations and charter changes stay without a trade (424B4/5 -0.3%, 424B3 -2.8%, S-3 +0.4%, charter -4.1% as a short in ten sessions).

**What carries the rule** (short, cleaned cases, right figure, 0.6% costs; to 2021 / since 2022 in brackets). Range = two average daily ranges in % of the price, which is also where the stop stands.

| range | paper | trades | 5 sessions, borrowing at 50% a year | 10 sessions | 5 sessions at 150% |
|---|---|---|---|---|---|
| under 26% | registration | 212 | +0.1% (-0.5 / +0.5) | +0.5% | -1.6% |
| under 26% | private sale | 278 | -0.2% (-0.7 / 0.0) | -0.6% | -1.9% |
| 26 to 40% | registration | 97 | +2.2% (-1.5 / +4.5) | +4.5% | +0.5% |
| 26 to 40% | private sale | 112 | +3.2% (+1.8 / +3.9) | +2.5% | +1.5% |
| **40%+** | registration | 71 | +5.3% (+4.7 / +5.7) | +8.5% | +3.5% |
| **40%+** | private sale | 51 | **+14.4% (+8.1 / +17.3)** | +11.9% | +12.7% |

Six in ten shorts were in shares too calm to earn anything.

**First checker (own program, own list of cases, also companies that no longer exist):** 40%+ group +9.3% in five sessions (213, t 5.0; +5.6 to 2021, +11.0 since), **31 dead companies nobody had looked at: +13.4% (t 4.3)**, equally wide shares without a paper -2.1%. 2010 to 2017 only 12 trades (+10.8%), too few for the mark of 30 set before: by the marks not passed, but not refuted. A step at 40%, no slope above it. One share rose 323% within the five sessions; worst trade -106%.
**Second checker (holding time):** sessions 6 to 10 add +3.1% after registrations (411, t 4.0, +2.4 / +3.5) and nothing to the account after private sales (467). Same money in each short beats money by the stop in every year since 2018.

**Live from today:** range under 26%: written down, not shorted. From 40%: up to 150% a year for borrowing and up to 1.5% of the account (before: about 1%). Ten sessions after a registration, five after a private sale. The desk's own limits (0.75% of the account at the stop, 1.5% in one share, eight at a time) stay.
**Honest:** the lines at 26 and 40% were drawn after seeing 2018 to 2026; expect half of it. Judged after 30 closed trades.

## A further filing in the same company (28 December 2026)

Marks written first (sha256 668eccf5...). Base: the rule as sharpened above, borrowing at 100% a year: **377 shorts since 2018, +5.8% each, median +8.6%, t 3.9** (+2.1% to 2021, +7.8% since).

| | cases | extra result | to 2021 / since | t (months) | verdict |
|---|---|---|---|---|---|
| A. The short is open, another filing comes: hold on from there | 85 | +1.0% | +0.1 / +1.5% | 0.5 | no |
| (without another filing, five sessions longer) | 229 | -0.3% | -0.5 / -0.2% | -0.2 | |
| **B. The short is closed, another filing comes within ten sessions: short again** | 38 (33 companies) | **+14.7%** | +11.6 / +16.9% | 6.5 | yes, mark was +3% |

Without its three best cases B still makes +11.5%. Typical order of events: shares sold privately, a week later the registration that lets their buyers sell. Until today the bot looked away for two weeks after the first filing. Now the company's next filing counts as soon as the short is closed; while it is open nothing changes. Few cases, and borrowing gets dearer the second time: the fee limit applies as always.
Script: `score_new_shares_again.py.txt`.

**Foreign companies' 6-K sales, only wide ranges** (marks first, 5a09e18b...): +6.6% in ten sessions at 100% a year (48 shorts, t 1.6), but -5.5% to 2021 and +14.5% since. Not passed (t 2 and both halves asked), as guessed. They stay a warning, no short.

## Shares that sellers did not deliver: a warning, no trade (28 December 2026)

Rule and guess written first. A share comes on the exchanges' list after five sessions with 10,000+ undelivered shares and 0.5%+ of all shares; after 13 sessions the sellers must buy in. Rebuilt from the SEC's files, 2017 to November 2026 (the exchange's own list agrees on the first day in 5 of 5 cases that could be compared).
Guess: forced buying lifts them. **Wrong way round:** from the next opening $5+ and $20M+ shares fell 6.5% behind shares that swing alike in five sessions and 13.2% in thirteen (278 cases, t -6.1; -3.0% in the first half, -23.4% in the second). Smaller ones -8.8% (910).
**No short:** with a stop +5.1% in ten sessions at 50% a year (+0.1% to 2021), +1.8% at 150%, -3.1% at 300%, and a share on this list is one that nobody can lend; that is why it is on the list. The live rule's shorts did better on listed shares (+7.2 against +1.5% in five sessions, 88 cases), so the rule does not avoid them: the broker's list decides.
Script: `score_undelivered.py.txt`.

## How big may it get? Written down before the first live trade of the new rule (28 December 2026, 15:01 UTC)

The rule as it runs now, day by day through the whole account since 2018 (419 shorts, eight at most, borrowing at 100% a year, `score_new_shares_size.py.txt`):

| money in each short | a year | deepest fall | worst day | worst trade |
|---|---|---|---|---|
| live today (about 0.6 to 1.5% of the account) | +4.0% | -3.7% | -1.4% | -0.8% |
| 1.5% | +4.8% | -3.8% | -1.4% | -0.9% |
| 3% | +9.7% | -7.6% | -2.8% | -1.9% |
| 5% | +16.4% | -12.5% | -4.6% | -3.2% |

- Most of it was made in 2025 and 2026 (+14 and +13% at 1.5%); 2018 and 2019 made nothing. Expect half.
- Where the stop sits hardly matters (mean +6.0 to +7.4% from one normal day's range to no stop at all); it only cuts the worst trade from -145% to -61% of the money in it. It stays.
- **What 30 trades can show:** one short swings by 26%, so the average of 30 is above +3% in 77% of cases if the edge is real, in 56% if it is half as good, and in 27% if there is none. Thirty good trades prove little, thirty bad ones say more: below -3% happens in 2% of cases if it is real, in 26% if there is nothing.

**So, fixed now:**
1. After 30 closed trades: average above +3% -> 2.5% of the account in each. Below -3% -> written down only, no more orders. Between: nothing changes.
2. After 60: average above +3% -> 3%, and never more than 25% of the account short through this rule. Below 0 -> written down only.
3. The average counts every trade after costs and borrowing, also the ones closed early. No trade is taken out afterwards.

(15:06 UTC, still before the first trade: steps 1 and 2 are counted on the shorts with a range of 40% and more only, see the next part. The calmer half gets no more money whatever happens.)

## Two more looks: smaller shares, and where the profit sits (28 December 2026)

**Smaller shares: no.** Marks first (+4% a trade, both halves, t 2.5): the bot now reads what the broker really lends, so turnover would no longer have to be the limit. Range of 26% and more, borrowing at 150% a year, wider costs:

| | shorts | average | to 2021 / since | t (months) |
|---|---|---|---|---|
| $5M to 20M a day, price $5+ | 217 | +2.9% | +0.4 / +3.9% | 1.6 |
| $2M to 5M a day, price $5+ | 145 | +0.7% | -4.6 / +2.2% | 0.3 |
| $5M+ a day, price $2 to 5 | 555 | +2.2% (one lost 177%) | -2.9 / +3.8% | 1.6 |

I had guessed that the first and third would pass. The limits of $20M and $5 stay.

**Where the profit sits.** The live rule split by the range of two normal days, borrowing at 100% a year:

| range | shorts | average | won | t (months) | to 2021 / 2022-24 / 2025-26 |
|---|---|---|---|---|---|
| 26 to 40% | 247 | +1.7% | 57% | 1.1 | +0.3 / -0.8 / +4.5% |
| 40 to 50% | 79 | +8.3% | 66% | 2.7 | +6.5 / +6.5 / +10.3% |
| 50 to 70% | 89 | +16.9% | 83% | 6.1 | +10.2 / +12.7 / +24.7% |
| 70% and more | 21 | +22.8% | 90% | 6.2 | three cases / +26.0 / +22.6% |
| **40% and more together** | **180** | **+13.6%** | 76% | 6.6 | +8.7 / +11.9 / +17.4% |

The wilder the share, the more a sale of new shares costs it, step by step; the same wild shares without a filing do not fall. That fits the reason: such prices are held up by people who trade for a few days, not by owners who would take new shares.
**Changed:** range of 26 to 40%: half the money, and only where borrowing costs at most 50% a year (it earned +4.2% before borrowing; if only half of that is real, a dear loan eats it). 40% and more: as before.
**Honest:** seen on the same years as everything else here, so expect half. About 20 to 40 such shorts a year, fewer once the broker has none to lend.
Scripts: `score_new_shares_smaller.py.txt`, `score_new_shares_by_range.py.txt`.

## Is it the filing, or do such shares simply fall? (28 December 2026, 15:10 UTC)
All forms and all 8-K items in the shares with a range of 40% and more ($5+, $20M+ a day, since 2018), measured like the live rule: short ten sessions, stop, 0.6% costs, 100% a year for borrowing.
Marks first: t 3.3 (about 25 forms), four points better than equally wild shares without any paper that brings shares, both halves. My guess: the prospectuses 424B3 and 424B5 as well, nothing else.

| filing | shorts | average | t (months) | to 2022 / since |
|---|---|---|---|---|
| **no such paper (equally wild)** | 888 | **+0.6%** | 0.4 | -3.4 / +4.4% |
| S-1 | 37 | +17.8% | 4.4 | +15.6 / +19.2% |
| registration effective | 70 | +15.0% | 4.6 | +7.0 / +21.3% |
| private sale (8-K 3.02) | 84 | +15.0% | 4.4 | +15.1 / +14.9% |
| 6-K of a foreign company, any content | 108 | +10.4% | 3.0 | +4.2 / +13.2% |
| prospectus 424B5 | 57 | +8.4% | 1.8 | +3.2 / +13.4% |
| results, contracts, other news (8-K 2.02, 1.01, 8.01) | 40 to 95 | -1.3 to +3.3% | up to 1.0 | |
| insiders' trades (Form 4) | 134 | -9.4% | -2.7 | -11.7 / -6.3% |

So the fall comes with the filing, not with the wildness: the three papers of the live rule stand alone and nothing else passes. Whoever is short such a share without one of these papers earns nothing. My guess about 424B5 was
right in size but not proven; 424B3 has too few cases. Foreign companies' 6-Ks come close: they hold sales of shares among much else, and picking those out by their words failed yesterday's mark.
Script: `score_wild_shares_all_forms.py.txt`.

## Does the cash filter throw good shorts away? (28 December 2026, 15:20 UTC)
The rule leaves out companies that make a profit or have cash for four quarters. That was found over all ranges. Mark fixed first for dropping it from 40% range on: 25 cases, +6%, t 2, both halves. Only numbers filed before the entry count.

| range 40%+ | shorts | average | t | won | to 2021 / 2022-24 / 2025-26 |
|---|---|---|---|---|---|
| cash under 2 quarters | 88 | **+18.0%** | 5.5 | 82% | +5.5 / +13.9 / +22.9% |
| 2 to 4 quarters | 26 | +5.7% | 1.3 | 65% | +3.0 / -4.4 / +12.9% |
| 4 quarters and more, or a profit | 25 | +6.3% | 1.4 | 64% | +12.3 / -7.3 / -3.0% |
| no usable numbers (foreign, new) | 40 | +13.2% | 2.7 | 78% | +13.8 / +16.9 / +9.1% |

Not passed (t 1.4, minus since 2022): **the filter stays.** I had guessed that the cash would make no difference. It does: the company that needs the money most sinks most, because it has to sell at any price and will come again.
Not used for the size of the trades: that split was seen only now, on the same cases. It is written down as a guess for the live ones: under two quarters of cash will do better than the rest.
Script: `score_wide_cash.py.txt`.

## Broke and wild: can the short be there before the paper? (28 December 2026, 15:20 UTC)
Reason, written first: a company without money whose share has just gone wild will sell shares into it, soon. Cases: the 888 openings of equally wild shares (range 40%+) from the table above that had no paper in the ten sessions before, split by the cash the
company had last reported. Same short as the live rule. Mark: 60 cases, +6%, t 3, both halves, 5 points better than companies with cash. Guess: "+5%, just not passed; the paper follows in 40% against 15%".

| cash for | shorts | average | t | to 2022 / since | a paper follows within ten sessions |
|---|---|---|---|---|---|
| **under 2 quarters** | 186 | **+5.8%** | 2.2 | +1.6 / +7.2% | **39%** (these +11.2%, the others +2.4%) |
| 2 to 4 quarters | 73 | -9.3% | -2.1 | -8.5 / -10.3% | 33% |
| 4 quarters and more, or a profit | 264 | -5.4% | -3.4 | -5.8 / -4.6% | 17% |
| no usable numbers | 365 | +4.4% | 2.2 | -1.0 / +8.4% | 20% |

**Not passed, by a hair, and the guess was right in every number.** The reason holds: who needs money sells shares, more than twice as often, and the fall comes with the sale. But without the paper six in ten times nothing comes, and then the short earns little.
No rule. Two uses: a line in the counted table, and a warning the other way round: **shorting a wild share of a company that has money loses 5 to 9%** (337 cases, both halves).
Look again in July 2027 with the cases since 28 December 2026 only (about 30 a year; prices and SEC figures are enough, nothing has to be collected live).
Script: `score_broke_and_wild.py.txt`.

## The seller who stays against the seller who is done in one night (28 December 2026, 15:21 UTC)
A prospectus 424B5 can open a running sale (from now on a broker sells new shares at the market price, for days or weeks) or report a deal priced last night. If "somebody HAS to sell from now on" is what sinks a share, the first kind should fall further.
266 prospectuses since 2018 (range 26%+, $5+, $20M+ a day), sorted by machine from their first pages. Mark for the running kind without a paper of the live rule: 60 cases, +4%, t 2.7, both halves, 4 points better than the other kind. Guess: +6% against 0%.

| short, ten sessions | cases | average | t | to 2022 / since |
|---|---|---|---|---|
| running sale | 57 | +3.1% | 0.7 | +0.6 / +4.8% |
| priced in one night | 112 | +2.5% | 1.0 | -3.4 / +7.9% |
| priced in one night, range 40%+ | 31 | +12.1% | 2.0 | +6.1 / +19.3% |
| either kind, with a paper of the live rule in the ten sessions before | 72 | +13.9% | | |

**Not passed, and the guess was wrong: it makes no difference whether the seller stays.** What counts is once more how wild the share is and whether one of the three papers of the live rule is there. So the reason is less "somebody sells every day" than "new shares meet a
price nobody can explain". Nothing changes in the rule. The 31 one-night deals in the wildest shares are the best candidate for a fourth paper; found afterwards, so only new cases may decide (look again July 2027).
Script: `score_running_sales.py.txt`.

## Japan: warrants whose price moves along with the share (28 December 2026)

The Japanese way of selling new shares bit by bit: a bank gets warrants, exercises them a little below the price of the day and sells the shares, for months. 759 starts and 475 ends since November 2013, from the exchange's notices; rule and list fixed before any price (`score_japan_warrants.py.txt`), against 20 similar shares, from the next opening.

| | cases | 5 sessions | 20 sessions | t | halves |
|---|---|---|---|---|---|
| **start is announced** (before costs) | 586 | -1.2% | **-4.2%** | -5.8 | -2.9 / -5.4% |
| the same, $1M a day or more | 331 | -0.1% | -2.8% | -2.7 | -2.7 / -2.9% |
| all warrants used up, the seller is gone (after costs) | 409 | -1.0% | -0.1% | -0.1 | +1.8 / -1.9% |

- **Buying when the seller is gone fails**, as in America (`seller_gone.md`): the last warrants go in a jump of 19.5%, the notice marks its peak, and one company in five starts again within half a year.
- **Size decides, not how wild the share is:** new shares under 10% of the old ones +0.7%, 10 to 15% -1.4%, 15 to 25% -5.5%, above 25% -7.3% (20 sessions). In America it is the other way round: there the daily swing decides.
- Use: do not buy such a share for a month after the notice when it is 15% or more. A short only if it can be borrowed (from $2M a day: -4.8%, 127 cases, t -3.3, seen afterwards). The bot has been saving Japan's lending list every day since 28 December; look at it after 20 new cases.
- Weak spots: a tenth of the companies is gone from the price table; the sizes were read by a machine (two readings agree in 404 of 556, and the result holds in those).

## Small AND very wild, and a dearer loan (29 December 2026, 01:09 UTC)
Yesterday smaller shares were tested with every range mixed; afterwards it turned out that all the profit sits in ranges of 40% and more. Nobody had put the two together. Marks written first: +5% a trade, t of months 2.5, both halves, +2% without the
five best; borrowing at 200% a year, costs 1.25% each way (cheaper shares 1.75%).

| range 40% and more | shorts | average | without the five best | t (months) |
|---|---|---|---|---|
| $5M to 20M a day, price $5+ | 76 | +5.5% | +2.3% | 1.8 |
| $5M+ a day, price $2 to 5 | 276 | +2.2% (one lost 177%) | +1.1% | 1.1 |
| $2M to 5M a day, price $5+ | 39 | -3.2% | -8.4% | -0.7 |
| **the live group at the same dear costs** | 180 | **+10.2%** | +8.6% | 4.9 |

**Not passed, the limits of $20M and $5 stay.** I had guessed that the first two pass. The first has the right size but eight cases a year; look again when there are 100.

**The loan.** The live rule refused everything above 150% a year. Mark first: ranges of 50% and more, charged 300%: +6%, t 3, both halves, both kinds of paper, +4% without the five best.
**Passed:** +12.5% a short (109 since 2018, t 5.0; +5.5% to 2021, +14.8% since; registrations +11.3%, private sales +13.8%; +10.3% without the five best; with costs of 1.25% each way +11.9%). A range of 40 to 50% does not carry it (+2.7%, t 0.9).
**Changed:** the limit is 300% for a range of 50% and more; 40 to 50% keeps 150%. That adds about one trade to every five.
**Weak:** old fees are not known, every case was charged the same. The five of this year whose loan costs more than 150% today made +12, +51, +22, +38 and +31%, so there is no sign that the dear ones are the ones that get squeezed. Shorts with
a loan above 150% are counted apart (`loan_fee_pct`): **after ten of them, an average below zero means back to 150%.**
Scripts: `score_new_shares_small_and_wild.py.txt`, `score_new_shares_dear_loan.py.txt`.

**Range of 50% and more in the $5-20M group** (01:29 UTC, mark first: 15 fresh cases at +8%, and t 2 in the seen ones): seen +9.7% (37 cases, t 1.9, loan 150%, 1.25% costs; +30.8% to 2021, +3.8% since); fresh only **3** cases. Not added; count again at the end of 2027.

## Every kind of paper once more, only the wildest shares (29 December 2026, 01:13 UTC)
Range 50% and more, $5+, $20M+ a day, since 2018; short ten sessions, 0.6% costs, loan 100% a year. Mark for a new paper: 30 cases, +6%, t 3.3 (about 25 kinds), both halves, four points better than such shares without a paper.

| paper | shorts | average | t (months) | to 2022 / since |
|---|---|---|---|---|
| **none (equally wild)** | 446 | **-0.6%** | -0.2 | -6.4 / +2.9% |
| registration effective | 36 | +22.8% | 5.9 | +21.1 / +23.5% |
| S-1 | 25 | +22.1% | 4.8 | +28.3 / +18.6% |
| private sale (8-K 3.02) | 52 | +17.8% | 3.6 | +13.0 / +19.9% |
| prospectus 424B5 | 27 | +18.6% | 2.4 | +6.5 / +24.7% |
| 6-K of a foreign company | 62 | +7.7% | 1.5 | +1.2 / +9.6% |
| any other 8-K, 13G, Form 4 | 20 to 92 | -16.6 to +3.5% | under 1 | |

It is the paper, not the wildness, more clearly than ever. **424B5 misses the mark** (27 cases, t 2.4). Second look, fixed beforehand (15 fresh cases, +8%, t 2): companies that no longer exist and years before 2018, other prices, other
program: only **5** cases, +23.7%. Too few: no trade. Since today the bot writes each such prospectus down as a rejected short (`newshares.py`); decide at 15.
**The live rule on the same fresh companies** (range 50%+, ten sessions): registrations +14.3% (15, 87% won, one lost 111%), private sales +11.3% (12, 83% won).
Script of the second look: `score_prospectus_fresh.py.txt`.

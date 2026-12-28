# Kinds of company news our table did not know
28 December 2026. The bot's readers had written "none fits" on cards about these. Searched in the SEC's full text (8-K and 6-K, 2018 to 24 December 2026) with fixed phrases, sorted by the filing's own words, every remaining sentence read and the cases chosen before any price was opened. Entry at the opening of the next session, against the 40 most alike shares, $3+ and $2M+ a day. Mark: 40 cases, 2% after 0.6% costs, t 2.7, both halves.

| News | Cases | With the news | 1 session after | 5 | 20 | My guess (20) |
|---|---|---|---|---|---|---|
| FDA moves its decision date back | 33 | -0.4% | +1.1% | +2.1% (t 1.1) | +2.7% (t 0.8) | 0 |
| Drug company cuts staff | 38 | -2.6% | +0.9% | +0.5% | +1.2% (t 0.5) | -2% |
| Dividend cut or stopped | 46 | -5.9% | -1.7% (t -2.2) | -0.4% | -0.3% | -1% |
| Results announced early, better than its own forecast | 56 | +3.3% | +0.7% | -1.2% (t -1.8) | -2.0% (t -1.4) | +1% |
| Results announced early, worse than its own forecast | 12 | -6.7% | +0.2% | +0.9% | -2.2% | -1% |

**No trade in any of them.** What there is to earn is in the price at the next opening. The nearest is the first day after a dividend cut, and two thirds of those cases are from spring 2020.

**Could not be counted this way:** criminal charges (3 clean cases in 54 filings), bitcoin sold to repay debt (3 in 89), "strategic alternatives" of drug companies (1 in 31), early bad results (12 in 129). The phrases find annual reports and risk texts, not the event. They get no line in the table, so the readers still see that nobody has counted them.

Weak spots: only companies that still trade; at most the hits the search gives per phrase and year, so the lists are samples. "With the news" runs from the close two sessions before the entry to the entry.

Script: `score_kinds_of_news.py.txt`.

## A short seller publishes a report (28 December 2026)

Rule and guess (it falls on) were written first. 678 dated reports of 2017 to 2026 from the publishers' own archives and one weekly list, 439 of them on shares with a price of $2 and $5 million a day or more. Sold short at the first opening after the report, against similar shares; plus means it fell on.

| | Cases | Average | Middle | t | before July 2024 | after |
|---|---|---|---|---|---|---|
| 20 sessions (the rule) | 439 | -0.7% | +0.4 | -0.7 | -0.7 | -0.8 |
| 5 sessions | 439 | -0.6% | +0.1 | -0.8 | -0.1 | -1.3 |
| Fell 10% or more on the first day | 103 | -0.3% | -1.4 | -0.1 | -2.9 | +5.4 (33) |
| Shares that swing 6% a day or more | 78 | +2.6% | +4.7 | 0.8 | -0.9 | +7.8 (31) |

**Failed.** The day itself costs 5.8% (74% fall), and where the report came out before 09:25 New York the whole fall was already in the opening price (gap -7.2%, day -6.8%). No publisher has enough cases to be judged alone. 150 reports are on shares missing from the price table, many of them dead: that makes the short look worse than it was, but they would need +15% each to turn the verdict. Script: `score_short_reports.py.txt`.

## A company is put on an American blacklist (28 December 2026)

189 listings since 2019 on 38 days (Entity List, the Pentagon's 1260H list, the list of forbidden investments), bought at the first opening at home and held 20 sessions. Guess and rule first.

| | Cases / weeks | against the home index | against similar shares |
|---|---|---|---|
| All, 20 sessions | 189 / 38 | +1.0% (t 0.6) | -1.3% (t -1.2) |
| Lists that forbid investing | 110 / 12 | +1.2% (t 0.6) | -2.5% (t -1.9) |
| Lists that forbid trade | 79 / 28 | +0.7% (t 0.3) | +0.4% (t 0.2) |
| The ten sessions before Americans had to be out | 93 / 7 | +3.8% (t 1.8) | |

**Failed.** With 38 weeks only an effect of 4 to 5% could have been proven. No steady selling before a forced day. Usable all the same:

- The public moment is the filing stamp of the Federal Register (8:45 or 16:15 New York), one to several days before the printed date.
- "The Pentagon's list comes out in the first days of January" is wrong: June 2021, October 2022, January 2024, January 2025, June 2026. No date is announced for the next.
- After a court ruled in August 2026 that Hesai had not been heard, the Pentagon took a company off its list (Novogene). New names may get a warning first.
- Asked for by Congress in December 2025 and not on the June 2026 list: Xiaomi, WuXi Biologics, WuXi XDC, GenScript, Hua Hong, Shennan Circuit, Kingsemi, Gotion.

Scripts: `score_blacklists.py.txt`.

## Hacker attacks, and fires at a plant (28 December 2026)

Rule and guess (nothing) first. The papers were found with the SEC's word search and all items 1.05; 2,430 were read by code. A random look showed that most were merger contracts and warnings, so the filter was tightened before any price was loaded: 145 papers of 131 companies are left, 108 of them on shares with a price of $5 and $2 million a day or more. Bought at the first opening after the paper, against similar shares.

| | Cases | Average | Middle | t | before July 2024 | after |
|---|---|---|---|---|---|---|
| 20 sessions (the rule) | 104 | -1.4% | -1.9 | -1.5 | -1.8 | -1.0 |
| 5 sessions | 108 | -1.2% | -1.0 | -2.6 | -0.4 | -2.2 |
| Item 1.05 only, 5 sessions | 19 | -1.9% | -2.4 | -1.4 | | |

**Failed as a trade** (asked for: t 2.7 over 20 sessions). It is a warning all the same: in both halves the share went on lagging, so the dip is no bargain.

**Fires and explosions: not counted.** The SEC's papers of nine years hold about 14 fresh ones at companies of some size. Most plants that burn never lead to a paper of their own; the news stands in local papers.

Scripts: `score_hacks.py.txt`.

## The finance chief gone at once, the auditor gone, a big block bought back, a jury's verdict (28 December 2026)

Rules and guesses first (all were expected to fail). Papers found with the SEC's word search, October 2017 to November 2026, read by code, a random look at each kind before any price was loaded. Bought or sold short at the first opening after the paper, 20 sessions, against the 40 most similar shares, $5 and $2 million a day (auditors $2 and $1 million).

| Kind | Cases | 20 sessions | t | 5 sessions | Verdict |
|---|---|---|---|---|---|
| Finance chief leaves from one day to the next, first set | 32 | -5.4% | -2.8 | -2.8% | too few |
| The same, second set (other search words, written down before) | 27 | -4.1% | -1.4 | +3.3% | not passed |
| Both together | 59 | -4.8% | -2.8 | 0.0% | "do not buy", no short |
| Auditor resigns or will not stand again | 84 | +1.3% | 0.6 | 0.0% | nothing; most only merged with another firm |
| Big block bought back at once through a bank | 173 | +0.6% | 0.9 | +1.1% (t 3.1) | nothing for a month, a mild tail wind for a week |
| Jury's verdict, in the direction of the verdict | 27 | +0.2% | 0.1 | +2.2% (t 1.6) | too few; 20 of them lost: -2.8% in five sessions (t -2.0) |

Why the finance chief matters: nobody knows the books better, and nobody leaves such a job overnight for a nicer office. It is still only 59 cases in nine years with shares one could trade, about seven a year, and of the newest 18 half went the other way. The bot keeps reading these papers (8-K item 5.02) and now knows the number.

A company that winds itself up could not be counted: our price table holds only shares that still trade, and such a company does not.

Scripts: `score_exits.py.txt`.

## A large one-time dividend: the first purchase in this file that passed (28 December 2026)

| Step | Cases | Result | Verdict |
|---|---|---|---|
| 1. October 2017 to 2026, all special dividends, 20 sessions, 40 similar shares (rule first) | 181 | +0.7%, t 0.9 | failed |
| Seen afterwards in step 1: 3% of the price or more, five sessions | 78 | +2.0%, t 3.2 | to be checked |
| 2. 2009 to June 2017, never looked at, 3% or more, five sessions (rule first, asked for +1.0% and t 2) | 87 | +0.4%, t 0.8 | **failed** |
| Beside it in step 2: up to the last close at which a buyer still gets the money | 56 | +1.65%, t 3.2 | to be checked |
| 3. October 2017 to 2026, up to that close (rule first, asked for +1.5% and t 2; the first five days had been seen in step 1) | 58 | +2.7%, t 3.2, both halves | **passed** |
| 4. Both spans, read and chosen by the bot's own program: 2009 to June 2017 | 48 | +1.8%, t 2.4 | |
| The same, October 2017 to 2026 | 43 | +3.4%, t 5.8, 84% better than the market | |
| 5. Companies that paid or declared as much within the last year (left out above; rule first, asked for +1.5% and t 2, guess: fails) | 56 | +2.3%, t 3.0; +2.7% (19) and +2.1% (37) | **passed**, taken in |

Steps 2 to 4 are measured against the average of SPY and IWM, the dividend counted as money received, bought at the first opening after the paper. Attack on the result: a buyer who comes a whole day late (close of the first day) still had +1.7% and +1.9%, so it does not hang on the opening price. The jump before anybody can buy is +1.2% and +1.9%. The worst of all 147 cases was -10%. In step 5 one share (SCNX, +28%) makes +0.5% of the average, and of the last eight cases four lost. After the day without the dividend nothing more comes.

Why it should be so: the payment has a day everybody can see, and people who want it must buy before that day. It is the reverse of what our shorts live on (many new shares with a day everybody can see): here money goes out instead of shares.

What is weak: the way out was chosen after step 2 had been seen, and step 3 shared its first days with step 1, so this is one clean pass and not two. Only companies that still trade were counted. About nine cases a year of 3 to 25% of the price; from 25% on the exchanges cut the dividend off the price only after it is paid, so the last day is another one. At 2.5% of the account each that is about +0.5% a year: right, but small.

The bot does it by rule now (`src/tradebot/specials.py`). Two limits of the bot itself: it stores company reports only from $5 million of trading a day (the count began at $2 million), and it understood 26 of 32 real papers; the other six it misses. Judged at 20 closed trades or on 31 December 2028: it stays with +1% or more against the market after costs.

Scripts: `score_exits.py.txt` (step 1), `score_dividends.py.txt` (steps 2 to 5).

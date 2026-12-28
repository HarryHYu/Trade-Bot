# Running out of cash: rule written before 2022 to September 2025 was opened (24 Dec 2026)

**Where it came from.** In the fifth reader test the readers' best shorts had one reason in common: the company needs money or is about to bring new shares, right after a spike or a promotional release. When that was their reason, a filing for new shares followed
within three weeks in 10 of 17 cases, against 10% of all 497 cases. So: can plain numbers find these companies?

**Numbers.** Quarters of cash left = cash and short-term investments divided by the last quarter's operating loss, from the companies' own reports at the SEC (free, all companies). Used only 50 days after a quarter ends, 95 days after a year ends, so that nothing
is known too early. Compared with stocks of the same day, volatility, size and five-day move.

**Seen, October 2025 to December 2026**, stocks that swing 4%+ a day, next 20 sessions:

| Quarters of cash left | $2M+ a day, $1+ | $20M+, $5+, after a rise of 40%+ in five sessions |
|---|---|---|
| under 2 | **-4.8%** (2,339, t -8.2) | **-13.0%** (135, t -5.0) |
| 2 to 4 | -0.9% | -8.5% (71) |
| 4 to 8 | +1.5% | +0.1% (109) |
| 8 or more, or profitable | +0.8% | +1.1% (307) |

**Test on January 2022 to 26 September 2025, same script.**
1. **Warning** (nobody buys): under 2 quarters, 4%+ swing, $2M+ a day, $1+. Passes if the mean over 20 sessions is -1.5% or worse with t of -3 or below, and negative in at least three of the four years.
2. **Short:** under 2 quarters, 4%+ swing, $20M+ a day, $5+, up 40%+ in the five sessions before, held 20 sessions. Passes if the mean is -5% or worse with t of -2 or below, negative in at least three of the four years, **and** still -3% or worse without the
   cases that the rules for halted, doubled and new-share stocks already short.

## Result on January 2022 to September 2025: the warning passed, the short did not

| | Cases | Mean, 20 sessions | t | Years |
|---|---|---|---|---|
| 1. **Warning** | 3,912 | **-3.85%** | -8.6 | all four negative (-1.5, -4.2, -5.4, -3.8) |
| 2. Short | 215 | -14.4% | -6.7 | all four negative; the same spike with 8+ quarters of cash: +1.2% |
| 2. Short without stocks the other rules already short | 92 | -2.7% | -1.1 | two of four |

The price table was corrected on 24 December 2026: stocks that merged their shares later had passed the $1 and $5 marks wrongly. Before that the warning read -3.98% (4,215, t -8.7), the short -17.2% (284, t -9.4) and the short without the other rules' stocks -5.4% (109, t -2.3). The
warning passes as before. The short had passed; now it misses its own mark (-3% or worse without the other rules' stocks). It never went live.

**Then tried to break it.** The fixed lag of 50 days knows the numbers of late filers too early. With the day each company really filed: the warning keeps its strength (-3.6%, t -7.3, all four years; since October 2025 -4.1%, t -6.1). The short keeps its size (-15%,
-12%), but what is left without the existing rules is -1.3% (t -0.5) and, since October 2025, +0.5%. So: **the warning is real and goes live; the short is the old shorts seen from another side and does not get its own rule.** These figures are capped at 60% a stock.

## Next question: does cash tell which of the existing shorts work? (written before 2022 to September 2025 was split this way)

**Seen, October 2025 to December 2026,** with the live trade (stop, 1% costs, 50 or 150% a year to borrow, hedged, nothing capped), five sessions: new-share shorts of companies with 4 or more quarters of cash or a profit made 0.0% (116), all others +7.4% (83).
Companies without US quarterly numbers (mostly small foreign listings) were the best shorts of all three rules: +10.3% (151), against +1.6% (216) for the cash-poor and +1.5% (212) for the rest. For doubled and halted stocks little cash alone does not help: more
of them get squeezed.

**Test on the older period, same script (`realcash.py`), five sessions.**
A. The new-share rule stops shorting companies with 4+ quarters of cash or a profit if that group averages under +1% there too, and less than the others.
B. Doubled and halted stocks without US quarterly numbers get one size step more if they average +5% or more with t of 2 or above, and more than the rest.

## Result of A and B (24 Dec): both go live

Five sessions, January 2022 to September 2025, the live trade with all its costs.

| | Cases | Mean | t | Years |
|---|---|---|---|---|
| New shares, 4+ quarters of cash or a profit | 129 | -0.7% | -0.5 | |
| New shares, all others | 170 | +2.3% | 1.3 | |
| **Doubled and halted, no US quarterly numbers** | 196 | **+9.4%** | 2.7 | +12, +9, +12, +3 |
| Doubled and halted, the rest | 415 | +3.5% | 1.7 | |

These are the numbers with the price table as corrected on 24 December 2026. Before that: -0.6% (134), +1.2% (238), +10.6% (222, t 3.5) and +4.2% (502). Both answers are the same.

The larger size is used only for halted stocks, the numbers above join them with the doubled ones. Halted alone: +9.9% without US numbers (85, t 2.4) against +5.3% with (166) in 2022 to September 2025, +4.1% (61, t 0.8) against +0.6% (106) since. The same direction, on thinner ground.

**A. passed** (under +1% and less than the others): the new-share rule no longer shorts a company that does not need the money. Honest note: the new-share shorts as a whole made only +1.0% in these years (299, t 0.8). They keep the smallest claim of the three rules.
**B. passed** (+5% with t of 2 or more, and more than the rest): halted stocks of such companies get one size step more. The doubled ones already have the largest size allowed, so nothing changes there. Whether these shares can be borrowed is checked live; the study cannot know it.

## The warning on the readers' own cases (used data, only to see what the ban would do)

3,266 cases, all five sets of unseen cases the readers were tested on: in the 76 under the warning the stock lagged the day's average by 4.1% (range -6.5 to -1.7). The readers wanted to buy ten of them and lost 5.4% each; their other 722 buys made +0.4%. They shorted 20 and made +6.2%.

## How the live check was tested

`cash.py` reads each company's own reports at the SEC on demand. On 193 real companies it gave the same answer as the study in 189. In three of the other four the live answer was the better one (reports filed in the last weeks, which the study's tables did not have yet); the fourth was
a rounding fault, now fixed.

## Second look before going live (24 Dec)

An independent review found that companies with unusual labels in their accounts were read as "no US numbers" (15 of about 1,050 wild stocks). Four of them had cash for less than one quarter and would have escaped the ban. Fixed. B was then counted again without such companies: +9.4% a short
in 2022 to September 2025 (181, t 2.6, all four years up; +10.4% before the price table was corrected), +9.9% since (127). It stands. When the SEC does not answer, a short waits for the next pass and a purchase goes ahead with a note in the log.

## More debt due within a year than cash (28 December 2026, 17:21 UTC)
Rule first (`score_debt_due.py.txt`; balance sheets of all US companies, end of 2017 to September 2026). First report in 300 days in which debt due within a year is 1.5 times the cash or more and at least a quarter of the company's market value. Short from the next opening, against 40 similar shares, before costs of 0.6%.

| | cases | 20 sessions | 60 sessions |
|---|---|---|---|
| all | 150 | +1.5% (t 1.1) | +4.5% (t 2.3) |
| wild shares (4% a day and more) | 43 | +2.0% (t 0.6) | +6.2% (t 1.1) |
| shares we could sell short ($5, $20 million a day) | 52 | +0.2% (t 0.1) | +1.5% (t 0.6) |
| the same debt, but small against the company's value | 432 | +1.3% (t 2.7) | +1.8% (t 2.2) |
| the same shares two months BEFORE the report | 157 | +6.2% (t 4.2) | +10.8% (t 4.3) |

**Fails, as guessed (guess: +1% and +3%).** The fall comes before the report, not after it: the debt is large against the company's value because the share has already dropped. For the readers: no reason to sell on the day of the report, and no reason to buy the "cheap" share either. Half of the reports are missing (the SEC's table names only the last paper that carries a figure).


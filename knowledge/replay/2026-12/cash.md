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

## Result on January 2022 to September 2025: both passed, but the short is not new

| | Cases | Mean, 20 sessions | t | Years |
|---|---|---|---|---|
| 1. **Warning** | 4,215 | **-3.98%** | -8.7 | all four negative (-1.7, -4.6, -5.4, -3.7) |
| 2. Short | 284 | -17.2% | -9.4 | all four negative; the same spike with 8+ quarters of cash: +0.3% |
| 2. Short without stocks the other rules already short | 109 | -5.4% | -2.3 | three of four |

**Then tried to break it.** The fixed lag of 50 days knows the numbers of late filers too early. With the day each company really filed: the warning keeps its strength (-3.7%, t -7.8, all four years; since October 2025 -4.1%, t -6.1). The short keeps its size (-17%,
-12%), but what is left without the existing rules is -3.4% (t -1.2) and, since October 2025, +0.5%. So: **the warning is real and goes live; the short is the old shorts seen from another side and does not get its own rule.** These figures are capped at 60% a stock.

## Next question: does cash tell which of the existing shorts work? (written before 2022 to September 2025 was split this way)

**Seen, October 2025 to December 2026,** with the live trade (stop, 1% costs, 50 or 150% a year to borrow, hedged, nothing capped), five sessions: new-share shorts of companies with 4 or more quarters of cash or a profit made 0.0% (116), all others +7.4% (83).
Companies without US quarterly numbers (mostly small foreign listings) were the best shorts of all three rules: +10.3% (151), against +1.6% (216) for the cash-poor and +1.5% (212) for the rest. For doubled and halted stocks little cash alone does not help: more
of them get squeezed.

**Test on the older period, same script (`realcash.py`), five sessions.**
A. The new-share rule stops shorting companies with 4+ quarters of cash or a profit if that group averages under +1% there too, and less than the others.
B. Doubled and halted stocks without US quarterly numbers get one size step more if they average +5% or more with t of 2 or above, and more than the rest.

# A drug trial fails, or the FDA stops one: what comes after the first day?

28 December 2026. Rule and guess written at 14:03 UTC, before any price. 8-Ks since 2018 with "did not meet the primary endpoint" and seven similar phrases, or "placed on clinical hold"; no results reports (they repeat old news); first of the company in 120 sessions; the share fell 15% or more that day. Bought or shorted at the next opening, measured against 200 shares that had swung as much before the fall, and against the biotech fund XBI.

| | cases | 5 sessions | 20 sessions | 60 sessions | halves (20) |
|---|---|---|---|---|---|
| trial failed, share down 15%+ | 54 | +0.1% | -3.0% (t -0.8) | +2.2% (t 0.4) | -3.3 / -2.9 |
| of these, down 60%+ | 26 | | -6.0% (t -1.2) | -6.7% (t -0.9) | -6.6 / -5.5 |
| trial stopped by the FDA, down 15%+ | 41 | -1.3% | -9.1% (t -1.8) | -13.6% (t -1.9) | +1.1 / -16.3 |

**Guess: "-3% in twenty sessions at most, nothing certain". Right.** My second guess, a small bounce after falls of 60% and more because the cash holds the price, was **wrong**: nothing of it to be seen.
After a stopped trial the shares went on falling since 2022, but not before, and 41 cases are too few: no reason to buy, no trade.

Weak: a third of the reports belong to companies that are no longer listed and have no prices here. After a failed trial many merge or close, so the true numbers are probably worse for buyers.
Script: `score_trial_fails.py.txt`.

## Stopped trials in the public register (29 December 2026)

5,707 trials of companies terminated, suspended or withdrawn on ClinicalTrials.gov and last changed since January 2021; 1,524 fit one US share, 721 could be
traded ($2+, $1M+ a day). A short from the opening after the change: -0.4% against 40 look-alikes in five sessions (t -1.4), -0.1% in twenty (t -0.2), the same
before and after 2024. Shares that swing 3%+ a day: +0.4 and +2.7% (157), the wrong way. Only fresh stops (within 200 days of the end of the trial, no results
yet) in such shares: -0.7% in five sessions (52). **Not passed** (asked: -2.5%, t -2.5). The mark was in prereg.md before any price was looked at.
Weakness: the register shows only the day of the last change, so some days are wrong; that can hide a small effect, not a large one.

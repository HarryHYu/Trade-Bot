# Are our ideas better than any other stock of the same kind? (24 December 2026)

**Question.** Over ten sessions 68% of the shorts we picked "were right" against the S&P 500. Is that our choosing, or did such stocks simply fall?

**Measure.** Every idea since 27 November with a direction whose ten sessions are over (US stocks, one case per stock), from the close of the day it was flagged. Each is ranked among the stocks of its kind on the same day, with or without news: a daily swing within a
quarter of its own, turnover and price within a factor of three (at least ten such stocks). 50% is chance.

| Shorts | stocks | ours, typical | same kind, any news | rank among its kind |
|---|---|---|---|---|
| kept by Opus | 11 | +8.2% | +1.2% | 71% (t 2.5) |
| picked by Sonnet | 36 | +5.5% | +1.9% | 55% (t 1.0) |
| thrown away by Sonnet | 82 | +6.7% | +5.2% | 55% (t 1.2) |
| all flagged | 96 | +6.6% | +4.4% | 55% (t 1.4) |
| all flagged, $5+ and $20 million a day | 40 | +2.5% | +2.0% | 53% (t 0.5) |

| Longs | stocks | ours, typical | same kind, any news | rank among its kind |
|---|---|---|---|---|
| all flagged | 28 | -3.7% | -3.7% | 45% (t -1.0) |
| thrown away by Sonnet | 17 | -8.0% | -3.2% | 36% (t -2.1) |

**What it says.**
- About two thirds of what the flagged shorts "earned" was the kind of stock: small wild stocks fell in these weeks, news or not.
- Sonnet's choosing among shorts shows nothing yet: its picks and what it threw away rank the same. The longs it threw away were rightly thrown away.
- Opus is the only step that stands out, on 11 stocks, ten of them flagged in two weeks. The t-values count every stock as its own case, so they are too kind. The ninth test decides, not this table.
- Three weeks of December are one market mood. Nothing in the bot is changed because of this.

**For the next reviews.** Use this measure (script: `control.py.txt`; it needs the exported `leads.json`, their price histories and a table of daily prices and volumes of all US stocks) and not "right against the S&P 500". Look again at the end of January, when about three times as many
ideas have finished: if Sonnet's picks still rank no better than its rejects, the shortlist should be made by something cheaper, and the explorers' money should go elsewhere.

## The same measure on the readers' tests (3,930 cases, 28 October to 16 December; all of them used before, so a check and not a test)

From the next open to the fifth close, before costs, single moves capped at 20%. "Over its kind" is against stocks with the same swing, turnover and price; "over the week's cases" also takes off what the cases that were not traded did against theirs (results filings as a whole beat
their kind by 1.2%, which is not the readers' doing). t-values count each of the eight weeks as one group.

| Both readers want | trades | rank among its kind | over its kind | over the week's cases as well | by test |
|---|---|---|---|---|---|
| **Shorts, swing 4%+ a day** | 113 | 60% | +3.6% (t 4.6) | **+3.0% (t 4.6)** | +4.7, +0.8, +3.2, +3.8 |
| **Longs, swing under 4%** | 561 | 56% | +1.3% (t 8.3) | **+0.9% (t 4.7)** | +1.0, +1.8, +0.8, +0.3 |
| Shorts, swing under 4% | 105 | 56% | +1.2% (t 1.5) | +1.6% (t 2.1) | +2.1, +5.1, +0.2, +0.4 |
| Longs, swing 4%+ | 291 | 52% | +0.5% (t 0.7) | +0.8% (t 1.0) | +1.5, +0.2, +4.8, -1.0, -0.6 |

- Unlike Sonnet's shortlist, the readers do choose: the order of their probabilities agrees with the rank among the kind (correlation +0.089, five and a half standard errors). It stays with stocks that also had the same move over the last 20 sessions (+3.9% and +1.3%), so it is not momentum.
- It confirms the live rule: first places for shorts in wild stocks. After costs of about 0.6% that is some 2.4% a trade; a long in a calm stock keeps about 0.7%. Eight weeks of one autumn; the live test decides.
- Consequence for the money, to be looked at in January: the step with proof (readers) gets 20% of the budget, the step without (explorers, and Sonnet's choosing from their reports) 25 and 7%. The readers' lane already covers all filings of wild, liquid stocks (about 8 to 15 a day), so more money for them only
  helps if `max_per_run` is reached; look at that first.
- **Should the readers also read Sonnet's picks?** (They never see them.) On the 47 December picks that can be ranked, the readers had read them in the first replay: their order agreed with the rank among the kind no better than chance (-0.02), and both wanted only 10 of them. Nothing speaks for it; not built. On all 200 desk stories the
  nine wild shorts both wanted made +11% over their kind.

## Each stock in one group only (24 Dec, after an independent reviewer's remark)

Many stocks stood in both groups: picked one day, thrown out by Opus the next, thrown away by Sonnet a week later. Now each stock counts once, by its first idea; Opus or the risk limits can still throw it out within three days. (Sonnet turning down the same
idea again because the desk has it already does not count as throwing it away: a first version of this table made that mistake.) Shorts, ten sessions, ideas from 27 November on:

| | Kept | Thrown away |
|---|---|---|
| Right against the S&P 500 | 72% (54 stocks) | 59% (113) |
| Average and typical result | +3.1%, +4.1% | +6.4%, +6.3% |
| Rank among stocks of the same kind (chance 50%) | 57% (39) | 55% (69) |
| Our reason came true (hindsight review, longs too) | 53% (29 of 55 stocks) | 59% (94 of 159) |

Right a little more often, earning less, same rank, reasons no better: no sign that choosing helps, and none that it harms. Three weeks, one market.

## Does triage's priority mean anything? (24 Dec, exploratory)

Every item Haiku gave a US stock, a direction, novelty and materiality since the end of October, one per stock in five sessions, $2 and up: 556 cases. Bought or shorted its way at the first close after the bot saw the item, five sessions, against stocks of the same kind.

| | Rank (chance 50) | Size of the move, whatever the direction (chance 50) |
|---|---|---|
| All | 49 | 52 |
| Highest fifth by priority (131) | 51 | 53 |
| Falling, stock swings 4%+ a day, upper half by priority (58) | 57 | 55 |
| The same, lower half (55) | 46 | 54 |

Haiku says what an item is about. It does not know which way the stock goes, nor whether it moves at all. Good for sorting out noise, no reason to read one idea before another, except perhaps among falling ideas in wild stocks, where the readers' own lane
already sorts by it. Nothing changed. Script: `score_triage_priority.py.txt`.

## Right and yet no money: good drug news (24 Dec, seen by chance, not a test)

Ideas to buy a company on its own approval, trial result or FDA decision: the reason came true in 18 of 18, and the typical result over ten sessions was -1.1% against the market (15 stocks, a third of them ahead). The news was real and in the price before we read it. "Was our
reason right?" and "was there anything left to earn?" are two questions; a pick needs a yes to both.

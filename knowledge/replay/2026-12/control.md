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

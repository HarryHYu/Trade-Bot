# Insiders who pay up (24 Dec 2026)

**Idea.** Directors and officers must report within two days when they buy their own company's shares in the market. Most of them buy after a fall. That says little: they buy out of habit, or to calm people. Somebody who pays more after the stock has already gone up has less
reason to do so unless the business is going well.

**Data.** The SEC's own table of all such reports (Form 4), open-market purchases only, price paid close to the market price. Entry at the open of the first session after the filing date. Yardstick: stocks of the same day with the same volatility, the same last five days and
the same last 60 days, so a plain "rising stocks go on rising" does not count.

## Seen: 2015 to May 2021 (28,257 purchases). Some 70 versions were looked at, holding 5, 10, 20, 40 and 60 sessions

- The well-known versions are worth nothing: any purchase +0.2% in 20 sessions, three or more insiders together +0.1%, buying after a fall of 20%+ **-0.7%**.
- **$100,000+ after a rise of 20%+ in 60 sessions: +2.4% in 20 sessions (428 cases, t 3.9), all seven years up.** The same purchase without the rise: +0.1% (3,997). The neighbours agree: $25,000 or $300,000 instead, a rise of 20-30%, 30-50% or more, 5 or 60 sessions.
- It sits in smaller, livelier stocks: swing of 3%+ a day and $2M to $50M traded a day: **+5.9% (162, t 5.3, all seven years up)**. In the others +0.3% (269).

## The test, fixed before the years 2022 to 2026 were opened with this question

Script: `score_insiders.py.txt`, run once as `payup.py old 20` and once as `payup.py new 20`. 20 sessions, against the yardstick, before costs (0.6% there and back).

1. **Main question, the version to trade** (line 2 of the script): directors and officers together report purchases of $100,000+ on one day, stock up 20%+ over the 60 sessions before, swing 3%+ a day, $2M to $50M traded a day, $1+.
   **Passed on January 2022 to September 2025 if** the mean is +2.0% or more, t is 2 or more and at least three of the four years are above zero.
2. The whole group without the limits on swing and trading (line 1) is reported and should be above zero.
3. October 2025 to December 2026 is a second check: it must be above zero as well.

**What follows.** 1 and 3 both hold: a small paper long without any model, held 20 sessions, one more line for the readers and the research model ("insiders pay up"). Otherwise it is written down and dropped. Known weakness: companies that later disappeared are missing from the prices,
from the yardstick as well as from the cases.

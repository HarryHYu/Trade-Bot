# Insiders who pay up (24 Dec 2026)

**Idea.** Directors and officers must report within two days when they buy their own company's shares in the market. Most of them buy after a fall. That says little: they buy out of habit, or to calm people. Somebody who pays more after the stock has already gone up has less
reason to do so unless the business is going well.

**Data.** The SEC's own table of all such reports (Form 4), open-market purchases only, price paid close to the market price. Entry at the open of the first session after the filing date. Yardstick: stocks of the same day with the same volatility, the same last five days and
the same last 60 days, so a plain "rising stocks go on rising" does not count.

## Seen: 2015 to May 2021 (31,587 purchases; computed again on 24 December 2026 with the corrected price table). Some 70 versions were looked at, holding 5, 10, 20, 40 and 60 sessions

- The well-known versions are worth nothing: any purchase +0.3% in 20 sessions, three or more insiders together +0.1%, buying after a fall of 20%+ **-0.9%**.
- **$100,000+ after a rise of 20%+ in 60 sessions: +2.2% in 20 sessions (479 cases, t 3.6), all seven years up.** The same purchase without the rise: +0.1% (4,247). The neighbours agree: $25,000 or $300,000 instead, a rise of 20-30%, 30-50% or more, 5 or 60 sessions.
- It sits in smaller, livelier stocks: swing of 3%+ a day and $2M to $50M traded a day: **+5.1% (201, t 3.9, all seven years up)**. In the others +0.2% (281).

## The test, fixed before the years 2022 to 2026 were opened with this question

Script: `score_insiders.py.txt`, run once as `payup.py old 20` and once as `payup.py new 20`. 20 sessions, against the yardstick, before costs (0.6% there and back).

1. **Main question, the version to trade** (line 2 of the script): directors and officers together report purchases of $100,000+ on one day, stock up 20%+ over the 60 sessions before, swing 3%+ a day, $2M to $50M traded a day, $1+.
   **Passed on January 2022 to September 2025 if** the mean is +2.0% or more, t is 2 or more and at least three of the four years are above zero.
2. The whole group without the limits on swing and trading (line 1) is reported and should be above zero.
3. October 2025 to December 2026 is a second check: it must be above zero as well.

**What follows.** 1 and 3 both hold: a small paper long without any model, held 20 sessions, one more line for the readers and the research model ("insiders pay up"). Otherwise it is written down and dropped. Known weakness: companies that later disappeared are missing from the prices,
from the yardstick as well as from the cases.

## Result (24 Dec): passed, but only just

**A fault in the script was found after the run.** A buyer who is officer and director at once (most chief executives) was counted twice, so for them the limit was really $50,000. Both versions are shown; the corrected one is what the rule says and what goes live.

| 20 sessions, against similar stocks, before costs | As run | **Corrected** |
|---|---|---|
| 1. The version to trade, 2022 to September 2025 | +2.93% (198, t 2.6) | **+2.38% (180, t 2.2)**; 2022 +1.3, 2023 +6.9, 2024 -0.05, 2025 +1.4 |
| 2. All sizes and swings, same years | +2.22% (366, t 3.2) | +1.90% (339, t 2.7) |
| 3. The version to trade, October 2025 to December 2026 | +5.01% (95, t 1.8) | +3.92% (87, t 1.2) |
| For comparison, seen before: 2015 to May 2021 | +5.11% (201, t 3.9) | +6.33% (181, t 4.8) |

Needed: +2.0%, t of 2, three of four years, and the last year above zero. All met, with little to spare.

**Price table corrected on 24 December 2026** (`price_table.md`); all figures of this note are the new ones. The old table showed stocks that merged their shares later at many times their real price. The price the insider paid then did not fit, and the purchase was left out. Those purchases did worse than the rest, so here the mistake flattered a long rule:
7 cases came back in 2022 to 2025 (-1.5% on average), 35 in 2015 to May 2021 (+3.0%). Before, the corrected column read +2.49% (173, t 2.05), +1.99% (331, t 2.6), +3.93% (87, t 1.2) and +7.07% (146, t 6.0). The verdict is the same.

**Trying to break it (corrected version).**
- Against the 15 stocks most like it on that day (same rise, same swing) without an insider purchase: +5.7%, +1.7%, +3.2% in the three periods. Bought one session later: +5.1%, +1.7%, +4.2%. So it is not just "rising stocks go on rising", and not a matter of hours.
- **A few large winners make the profit.** Only 52% beat their lookalikes. Without the best 5% nothing is left in 2022 to 2025.
- **Against the index it made nothing in 2022 to 2025:** with 0.6% costs and an S&P 500 hedge -0.4% a trade (+6.0% in 2015 to 2021, +1.3% since). Small lively stocks as a group did badly in those years, and the insiders' picks only did less badly.
- Close stops cost money from 2022 to September 2025 (2 ATR: -1.3%, 3.5 ATR: -0.8%, none: -0.4%); since then they helped a little (+1.8%, +1.6%, none +1.3%, 87 trades).

**What follows, as fixed beforehand:** a small paper long, about 1% of the account, held 20 sessions, stop far away at 40%, at most 6 at a time. It is not a money machine by itself. Its use is as a counterweight: the short rules bet against the same kind of stock, and until now the desk had
no tested reason to own any of them. Judged after 30 closed trades like the others.

**Not live as planned:** the extra line for the readers. A purchase of $100,000+ already reaches them as a filing, and the evidence is too thin to push them.

**In the account (24 Dec, `port_c.py`).** Next to the three short rules, 2022 to 22 December 2026: +9.3% a year without it, +9.2% with it, worst fall -6.8% and -6.9%. The weekly results run slightly against each other (-0.08). At 2% or 3% a position the return stays the same and the worst fall grows to -8.9% and -12.6%.
Next to the two short rules that still trade (without "doubled"): +5.5% a year either way (about 0.2 points less since the missing halt lists are filled in), worst fall -5.6% and -5.3%; at 2% or 3% a position -7.5% and -11.5%.
(Price table corrected on 24 December 2026, average of 200 orders of the day's stocks; before, +11.4% and +11.4%, -7.4% and -7.6%.)
So "counterweight" is a generous word: it has cost nothing and brought nothing. It runs small because the test passed and the consequence was fixed beforehand, not because it is expected to earn much. Do not enlarge it.


**Bought in a share offering? (24 Dec, a look at used cases.)** "$9,999,990 at $30.00" is an insider taking part when the company sells new shares, not somebody buying in the market, and new shares are bad news elsewhere (`new_shares.md`). Taking a price in whole quarters, or several insiders at exactly one price, as the sign of it:

| Against similar stocks, 20 sessions | 2015 to 2021 | 2022 to Sep 2025 | since |
|---|---|---|---|
| looks like an offering | +4.3% (50) | -2.2% (42) | +8.7% (21) |
| the rest | +7.1% (131) | +3.8% (138) | +2.4% (66) |

Worse in two periods, better in the third. The bar set before looking was all three, so the rule stays. Worth another look when 30 live trades are judged (`score_insiders_offerings.py.txt`).
